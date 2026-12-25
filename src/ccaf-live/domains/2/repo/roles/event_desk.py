"""
The event desk: each agent has only the tools of its own job.

A team of three writes a report on one event.
  - A gate in code holds the order of the calls.
  - The writer asks the coordinator for anything new.

Run:
  python -m roles.event_desk          scripted replies, no key
  python -m roles.event_desk --live   real Claude (key in .env)
"""

from __future__ import annotations

import json
import re
from functools import partial

from agent.loop import Run, run_agent
from backend import documents, payouts, store
from descriptions import lookups
from descriptions.lookups import fail, input_problem, ok, read_result
from roles.first_call import run_first, worked
from roles.gate import LOOK_UPS, must_wait
from roles.team import TEAM, TOOLBOX, Role, tools_for
from roles.team_tools import HANDLERS, Work, sources_in

MOST_QUESTIONS = 3  # that the writer may send to the coordinator for one report

# Names for the types below, from the inside out.
# One agent's work: who it was and what it did, ("researcher", run).
AgentRun = tuple[str, Run]

# The work of the whole team: one entry for each agent that was started.
AgentRuns = list[AgentRun]


def quiet(line: str) -> None:
    """The default log: say nothing."""


def form_request(document_id: str, form: str) -> str:
    return f"This claim form ({document_id}) has come in. What happened at the event?\n<document>{form}</document>"


def writer_request(event: dict, claims, findings: str) -> str:
    return (f"Write the report about flight {event['flight']} on {event['date']}: what happened, whether the weather was part of "
            f"the reason, and what we pay for {' and '.join(claims)}.\n\nThe event: {json.dumps(event)}\n\nFindings:\n{findings}")


class EventDesk:
    """One report about one event. The coordinator is this code, not Claude: the order of the jobs is always the same."""

    def __init__(self, client, document_id: str, claims, *, log=quiet):
        self.client, self.claims, self.log = client, claims, log
        self.work = Work(document_id, sources={document_id: documents.document(document_id)["text"]})
        self.runs: AgentRuns = []  # who worked, in order, and what each one did
        self.questions = 0

    def write(self) -> str:
        """From the claim form to the filed report. Returns the report's number, or "" when a person has to go on."""
        form = self.work.sources[self.work.document_id]
        facts = self.start("researcher", form_request(self.work.document_id, form), first="record_event")
        if not (self.work.event and facts.finished):
            return self.give_up("the researcher brought no facts")
        checks = self.start("claims checker", f"Which of these claims are covered, and what can be paid? {', '.join(self.claims)}")
        if not checks.finished:
            return self.give_up("the claims were not checked")

        findings = f"researcher:\n{facts.answer}\n\nclaims checker:\n{checks.answer}"
        self.start("writer", writer_request(self.work.event, self.claims, findings))
        return self.work.report_id or self.give_up("the writer filed no report")

    def start(self, name: str, request: str, first: str = "") -> Run:
        """One agent in a conversation of its own, with the tools on its own list."""
        role, place = TEAM[name], len(self.runs)
        agent = {"system": role.job, "tools": tools_for(role), "call_tool": partial(self.call_tool, role)}
        run = run_first(self.client, request, first, log=self.log, **agent) if first else run_agent(self.client, request, **agent)
        self.runs.insert(place, (name, run))  # before the ones that were started from inside this run
        return run

    def call_tool(self, role: Role, name: str, args: dict) -> dict:
        """Every call of the team comes through here: is the tool on the list, is the input right, does it have to wait?"""
        if name not in role.tools:  # it was never sent, but a call can still arrive
            return fail(f"the {role.name} has no tool {name}")
        if problem := input_problem(TOOLBOX[name]["input_schema"], args):
            return fail(problem)
        if reason := must_wait(self.work, name, args):
            self.log(f"[4] {role.name}, {name}: refused\n    {reason}")
            return fail(reason)
        if name == "ask_coordinator":
            return self.find_out(**args)
        if name not in HANDLERS:
            result = lookups.call_tool(name, args)
        else:
            try:
                result = ok(HANDLERS[name](self.work, **args))
            except (LookupError, ValueError) as problem:
                result = fail(str(problem))
        self.note(name, args, result)
        return result

    def note(self, name: str, args: dict, result: dict) -> None:
        """What a result changes for the calls after it, and the lines of the run."""
        data = read_result(result)
        if not result["isError"]:
            self.work.keep(sources_in(name, data))
        if name == "record_event":
            self.log(f"[4] record_event: {data.get('error') or 'done, the look-ups are open'}")
        elif name == "verify_fact":
            found = data.get("error") or ("yes" if data["is_verified"] else f"no\n    {data['note']}")
            self.log(f"[5] {args['words']} in {args['source']}: {found}")

    #   Good practice: Send work outside an agent's role back to the coordinator, which starts the right subagent, instead of giving that agent the other role's tools.

    #   Bad practice: Giving the writer search tools just in case: like the old writer in Step 1, it redoes the research itself and writes figures nobody found.

    # find_out(): the code behind the tool ask_coordinator: the researcher looks up the writer's question.
    #   def find_out(...)  makes a function with this name
    #   self               the EventDesk object it works on
    #   question: str      input: the writer's question, as one sentence
    #   -> dict            returns a tool result: the answer with its
    #                      sources, or an error
    def find_out(self, question: str) -> dict:
        # Step 6:

        # If the writer has asked MOST_QUESTIONS (3) already, we return an error with fail(): the rest goes into the report as still open.
        if self.questions == MOST_QUESTIONS:
            return fail(f"{MOST_QUESTIONS} questions were the limit. Say in the report what is still open")

        # We count this question in self.questions (+= 1).
        self.questions += 1

        # We log the writer's question.
        self.log(f'[6] the writer asks: "{question}"')

        # We start the researcher in a conversation of its own, with its own tools, and give it the writer's question.
        #   self.start(...)       runs the agent called "researcher"
        #   f"{question}\n\n..."  the question, an empty line, and a note:
        #                         the event is recorded already
        #   json.dumps(...)       the event as JSON text, for that note:
        #                         {"flight": "TA214", ...}
        #   run = ...             the Run: its answer and the calls it made
        run = self.start("researcher", f"{question}\n\nThe event is recorded already: {json.dumps(self.work.event)}")

        # We start an empty dict for the sources; a dict keeps each one once, in the order found.
        sources = {}

        # We go through every call the researcher made.
        for call in run.calls:
            # We look only at results that came back without an error.
            if not call.result["isError"]:
                # Each source that this result has opened goes into the dict as a key.
                #   read_result(call.result)    the result's JSON, as a dict
                #   sources_in(call.name, ...)  what it opened: name -> text
                #   for source in ...           goes through the names
                #   sources[source] = None      the name becomes a key; its
                #                               value is not used
                for source in sources_in(call.name, read_result(call.result)):
                    sources[source] = None

        # If the researcher didn't finish or named no source, we return an error with fail(): an answer without a source is only an opinion.
        if not (run.finished and sources):
            return fail("The researcher found no source for that. Say in the report that it is still open")

        # We log the researcher's answer.
        self.log(f"    the researcher: {run.answer}")

        # We return the question, the answer and the sources to the writer, as a tool result without an error.
        #   ok({...})             wraps the dict as a tool result, no error
        #   "answer": run.answer  what the researcher wrote at the end
        #   list(sources)         the dict's keys as a list: the sources'
        #                         names, each once
        return ok({"question": question, "answer": run.answer, "sources": list(sources)})

    def give_up(self, why: str) -> str:
        payouts.open_ticket(team="claims team", note=f"No report for {self.work.document_id}: {why}.")
        return ""


def calls_of(run: Run) -> str:
    """The names of the called tools in order, each once, with a count when there were more."""
    names = [call.name for call in run.calls]
    return ", ".join(name + (f" x{names.count(name)}" if names.count(name) > 1 else "") for name in dict.fromkeys(names)) or "none"


def kinds(blocks) -> str:
    """The blocks of one reply in order: "text", or "tool_use record_event"."""
    return ", ".join(block.type + (f" {block.name}" if block.type == "tool_use" else "") for block in blocks) or "nothing"


def main() -> None:
    from claude_env import LIVE, get_client, reply, text, tool_use
    from demo.event_report import CLAIMS, EARLIER, FORM, scripted_claude
    from explain import explained
    from roles.first_call import allows, must_call_a_tool
    from roles.old_team import ALL_TOOLS, old_call_tool

    say = explained({
        1: "The writer only has to write up what others found, but it may use every tool there is.",
        2: "Each agent gets the tools of its job. What isn't on the list is never sent to Claude.",
        3: "What each choice allows. Many models refuse the last two, so code sends auto and checks.",
        4: "Code holds the order. A call that comes too early gets an error with the step to do first.",
        5: "The small check stays with the writer. The tool only looks into what the team has opened.",
        6: "New research is the researcher's job. The writer gets the answer and its source.",
        7: "With any, the reply has to be a tool call and nothing else. Thinking is off, and the model must take it.",
    })
    client = get_client([scripted_claude] * 60)  # the scripted stand-in answers whatever the code sends

    def show(report: str) -> None:
        for line in report.splitlines():
            print(f"    {line}")

    print("BEFORE, one list of tools for everybody")
    store.reset()
    say(f"[1] the writer's list: {len(ALL_TOOLS)} tools\n    6 of the document desk, 3 of the payout desk, file_report")
    print("  its colleagues have found:")
    show(EARLIER["findings"])
    writer = TEAM["writer"]
    run = run_agent(client, writer_request(EARLIER["event"], CLAIMS, EARLIER["findings"]), system=writer.job, tools=ALL_TOOLS,
                    call_tool=old_call_tool)
    print(f"  the writer called: {calls_of(run)}\n  opened again: {', '.join(store.READS) or 'nothing'}\n  its report:")
    report = store.REPORTS[-1]["text"] if store.REPORTS else "none"
    show(report)
    amounts = dict.fromkeys(amount for amount in re.findall(r"\$[\d,]+", report) if amount not in EARLIER["findings"])
    print(f"  amounts that no colleague had found: {', '.join(amounts) or 'none'}")

    print("\nAFTER, a short list for each job")
    store.reset()
    for role in TEAM.values():
        say(f"[2] {role.name}: {', '.join(role.tools)}")
    say("[3] first reply              auto  any  named tool")
    for what, answer in (("is only text", reply("end_turn", text("Which flight is it?"))),
                         ("calls a look-up", reply("tool_use", tool_use("a", LOOK_UPS[0], {}))),
                         ("calls record_event", reply("tool_use", tool_use("a", "record_event", {})))):
        may = ["yes" if allows(choice, answer) else "no" for choice in
               ({"type": "auto"}, {"type": "any"}, {"type": "tool", "name": "record_event"})]
        print(f"    {what:<25}{may[0]:<6}{may[1]:<5}{may[2]}")

    print(f"\nA claim form comes in, {FORM}")
    desk = EventDesk(client, FORM, CLAIMS, log=say)
    report_id = desk.write()
    print(f"  the report: {report_id or 'none, a person goes on'}")
    show(store.REPORTS[-1]["text"] if report_id else payouts.TICKETS[-1]["note"])

    print("\nWho called what")
    for name, run in desk.runs:
        print(f"  {name}: {calls_of(run)}")

    print("\nThe same claim form, now with tool_choice any")
    researcher, run = TEAM["researcher"], desk.runs[0][1]
    first = next((message["content"] for message in run.messages if message["role"] == "assistant"), [])
    print(f"  with auto, the researcher's first reply was: {kinds(first)}")
    model, answer = must_call_a_tool(client, form_request(FORM, documents.document(FORM)["text"]),
                                     system=researcher.job, tools=tools_for(researcher))
    say(f"[7] {model}, tool_choice any, thinking off")
    if isinstance(answer, str):
        print(f"    refused: {answer}")
    else:
        print(f"    the reply: {kinds(answer.content)}\n    any allows it: {'yes' if allows({'type': 'any'}, answer) else 'no'}")
        for call in (block for block in answer.content if block.type == "tool_use"):
            print(f"    {call.name}: {json.dumps(call.input)}")
    if not LIVE:
        print("\nClaude's part is scripted. Add --live to see what Claude does with these lists.")


if __name__ == "__main__":
    main()
