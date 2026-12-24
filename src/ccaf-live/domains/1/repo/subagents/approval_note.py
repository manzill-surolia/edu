"""
The approval note: subagents know only what their prompt says.

A coordinator starts researchers in one reply, then a writer.
  - Each subagent gets one message: the prompt the coordinator wrote.
  - Code checks the writer's prompt and the note's sources.
SYSTEM asks the coordinator for prompts that specify research goals
and quality criteria (the goal, and what a good answer needs) rather
than step-by-step procedural instructions, to enable subagent
adaptability: each subagent finds its own way to the goal.

Run:
  python -m subagents.approval_note          scripted replies, no key
  python -m subagents.approval_note --live   real Claude (key in .env)
  (the same team in the Agent SDK: python -m subagents.sdk_team)
"""

from __future__ import annotations

import json
from functools import partial
from threading import Lock

from backend import risk_files, store
from claude_env import LIVE
from coordinator.team import run_subagent
from loop.agent_loop import Run, one_by_one, quiet, run_agent
from subagents.definitions import NOTE_TEAM
from subagents.findings import left_out, read_findings, traced
from tools import claim_tools, note_tools
from tools.claim_tools import fail, ok, read_result, text_in
from tools.risk_tools import failure

ALLOWED_TOOLS = ("Agent", "hand_to_person")
# The coordinator's system prompt. It asks for subagent prompts with the goal and what a good answer
# needs, not a list of steps.
# NoteDesk(client, claim_id) takes it as system=SYSTEM and passes it to run_agent() in write().
# subagents/sdk_team.py gives the same text to the SDK: ClaudeAgentOptions(system_prompt=SYSTEM).
SYSTEM = """You prepare approval notes at the claims desk of Brightwater Insurance, a small insurer for homes and shops. A \
person has to approve a payment and wants to check every point of the note.

You don't search or write yourself: subagents do, and the Agent tool starts them. Its description says when each one fits. \
Start the researchers that don't need each other's findings in the same reply.

A subagent sees only the prompt you write. Put the claim file into every prompt, with the goal and what a good answer \
needs, not a list of steps. For note-writer, add every finding you got back, unchanged and as JSON.

When the note is filed, or a person has the claim, say so in one sentence."""


def request_for(claim_id: str) -> str:
    who = store.approver("storm")["approver"]
    return (f"The storm fund is on hold, so {who} must approve claim {claim_id}. Prepare the note for her.\n"
            + json.dumps(risk_files.claim_file(claim_id)))


def side_by_side(call_tool, calls: list) -> list[dict]:
    """Run the calls of one reply at the same time, each in a thread.

      - A thread only waits for Claude.
      - The scripted run has nothing to wait for: it takes them one by one.
      - The results keep the order of the calls.
    """
    if not LIVE or len(calls) < 2:
        return one_by_one(call_tool, calls)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=len(calls)) as pool:
        return list(pool.map(lambda call: call_tool(call.name, call.input), calls))


class NoteDesk:
    """One approval note: the coordinator, the subagents it starts, and the findings that came back."""

    def __init__(self, client, claim_id: str, *, team=NOTE_TEAM, system=SYSTEM, allowed_tools=ALLOWED_TOOLS, log=quiet):
        self.client, self.claim_id = client, claim_id
        self.team, self.system, self.allowed_tools = team, system, allowed_tools
        self.tools = note_tools.coordinator_tools(team)
        self.findings: list[dict] = []  # what the researchers have sent back so far
        self.replies: list[list[str]] = []  # the subagents asked for, one list per reply of the coordinator
        self.prompts: dict[str, str] = {}  # subagent -> the prompt it was started with
        self._log, self._one_line = log, Lock()
        for who in team.values():
            self.log(f"[1] {who.name} may use: {', '.join(who.tools)}")
        self.log(f"[2] the coordinator may use: {', '.join(allowed_tools)}")

    def log(self, line: str) -> None:
        with self._one_line:  # with --live, subagents that run side by side print here
            self._log(line)

    def write(self) -> Run:
        """From the request to the filed note. A run that ends without one gives the claim to a person."""
        run = run_agent(self.client, request_for(self.claim_id), system=self.system, tools=self.tools,
                        call_tool=self.call_tool, run_calls=self.run_calls)
        if self.claim_id not in store.NOTES and store.outcome(self.claim_id) == "not decided":
            store.hand_over(self.claim_id, f"no approval note: {run.stopped_by}")
        return run

    def run_calls(self, call_tool, calls: list) -> list[dict]:
        """All the calls of one reply. The findings are taken in when the whole reply is done, in the order of its calls."""
        names = [str(call.input.get("subagent_type")) for call in calls if call.name == "Agent"]
        self.replies += [names] if names else []
        # Step 3: Start parallel subagents in a single coordinator response, and run its Agent calls side by side.
        #
        #   Three researchers, incident-search, policy-analysis and shop-check, don't need each other's findings. Started one per reply, each waits for the one before: the second old version takes 4 replies for 4 subagents. Asked for in a single coordinator response, rather than across separate turns, they can work at the same time, and their results go back in one message.
        #
        #   Good practice: ask the coordinator in its prompt to start independent subagents in the same reply, and have your code run those calls at the same time.
        #   Bad practice: starting one subagent per reply when none needs another's result: each waits for the one before, as in the second old version's 4 replies for 4 subagents.
        #
        #   So run_agent() hands all the calls of one reply to this method, and side_by_side() runs them together with --live, one by one in the scripted run, where nothing waits: run_calls(call_tool, calls) does it.
        # The log names the subagents this one reply asked for; Claude decides how many it starts at once.
        self.log(f"[3] one reply, {len(calls)} call{'s' * (len(calls) > 1)}: {', '.join(names) or calls[0].name}")
        # side_by_side(call_tool, calls) gives each call a thread of its own with --live; the results keep the order of the calls.
        results = side_by_side(call_tool, calls)
        # run_tools() then sends every one of these results back to the coordinator in one user message.
        if len(calls) > 1:
            self.log(f"[3] {len(results)} results go back, in one message")

        for result in (r for r in results if not r["isError"]):
            found = read_result(result["content"]).get("findings")
            self.findings += found if isinstance(found, list) else []  # old_team.py's researchers send sentences
        return results

    def call_tool(self, name: str, args: dict) -> dict:
        """The coordinator's two tools."""
        # Step 2: Put the Agent tool, the mechanism for spawning subagents, on the coordinator's allowed tools.
        #
        #   Starting a subagent is a tool call like any other: the coordinator asks for the Agent tool, called the Task tool until Claude Code 2.1.63, with the subagent_type and its prompt. That tool is the mechanism for spawning subagents, so allowedTools must include it: without "Agent" on the list the coordinator can plan the whole note, and still nobody starts, as in the first old version.
        #
        #   Good practice: when a coordinator's job is to delegate, put the Agent tool on its allowed tools, because Claude starts every subagent by calling that one tool.
        #   Bad practice: telling the coordinator to delegate but leaving Agent off its list, as the first old version does: it plans the whole note, and no subagent ever starts.
        #
        #   So ALLOWED_TOOLS is ("Agent", "hand_to_person"), and any other tool the coordinator asks for is refused before it runs: call_tool(name, args) checks the list.
        # A tool that isn't in self.allowed_tools is refused with fail(message), so it never runs.
        if name not in self.allowed_tools:
            return fail(f"the tool {name} is not allowed for this agent")

        try:
            if name == "Agent":
                return self.start(text_in(args, "subagent_type"), text_in(args, "prompt"))
            return claim_tools.call_tool(name, {**args, "claim_id": self.claim_id})
        except KeyError as missing:
            return fail(f"the input has no {missing}, or it names no such subagent")

    def start(self, name: str, prompt: str) -> dict:
        """Run one subagent on the prompt of one Agent call."""
        who = self.team[name]
        if name == "note-writer":
            # Step 6: Include complete findings from prior agents directly in the subagent's prompt, checked before it starts.
            #
            #   note-writer can't search, so all it will ever know is its prompt. If the coordinator writes "Write the approval note from what the others found", as in the second old version, the writer has nothing to work from and no point of the note has a source. The incidents, the clause and the shop's record must be pasted into the prompt, unchanged.
            #
            #   Good practice: paste every earlier finding, unchanged, into the prompt of a subagent that builds on them, and check in code before it starts that none is missing.
            #   Bad practice: "Write the note from what the others found", as in the second old version: the writer never saw those findings, so no point of its note has a source.
            #
            #   So before the writer starts, code compares its prompt with every finding that came back, and refuses the start, naming what is missing: start(name, prompt) does it with left_out(findings, prompt).
            # left_out(self.findings, prompt) lists each finding whose claim, source or date isn't in the prompt, word for word.
            missing, so_far = left_out(self.findings, prompt), len(self.findings)
            self.log(f"[6] findings so far: {so_far}, in the prompt for {name}: {so_far - len(missing)}")
            # A prompt that leaves out a finding, or comes before any are back, is refused, and fail(message) says what is missing.
            if missing or not so_far:
                return fail(f"{name} did not start. Its prompt must hold every finding of the researchers, unchanged. "
                            f"Missing: {json.dumps(missing) if missing else 'all, because no findings are back yet'}")

        # Step 4: Start each subagent from one message: its context must be explicitly provided in the prompt.
        #
        #   A subagent doesn't see the coordinator's conversation: not the request, not the plan, not what the other subagents found. Subagents do not automatically inherit parent context or share memory between invocations, so whatever one needs, such as the claim file of CL-303, the coordinator must write into its prompt.
        #
        #   Good practice: write into each subagent's prompt everything it needs, the case's facts, the goal and what a good answer looks like, because that one message is all it starts with.
        #   Bad practice: a prompt like "check the shop on this claim" that points at things only the coordinator saw: the subagent has no claim file and works from guesses.
        #
        #   So each start is a new run whose whole history is that one prompt, and the log shows how long it is: start(name, prompt) runs it.
        # The log shows that the subagent gets 1 message, and how many characters the prompt has.
        self.log(f"[4]   {name} gets 1 message, {len(prompt):,} characters")
        # self.prompts keeps each prompt, so you can check later what a subagent was told.
        self.prompts[name] = prompt
        # run_subagent(client, who, prompt, call_tool, toolbox) starts a new history with the prompt as its only message.
        result, _ = run_subagent(self.client, who, prompt, partial(self.subagent_tool, who), note_tools.NOTE_TOOLS)

        if name == "note-writer" and (self.claim_id in store.NOTES or not result["isError"]):
            return self.filed()
        return result if result["isError"] else self.as_fields(name, read_result(result["content"])["findings"])

    def as_fields(self, name: str, last_message: str) -> dict:
        """A researcher's last message, checked and turned into data for the coordinator."""
        try:
            report = read_findings(last_message)
        except ValueError as problem:
            self.log(f"[5]   {name}: not accepted, {problem}")
            return failure("format", str(problem), retryable=True, subagent=name)
        found = report["findings"]
        dated = sum(bool(f["date"]) for f in found)
        self.log(f"[5]   {name}: {len(found)} finding{'s' * (len(found) != 1)} back, {dated} with a date")
        return ok({"subagent": name, **report})

    def subagent_tool(self, who, name: str, args: dict) -> dict:
        """The subagents' tools. Each subagent can use the ones in its own definition, and no others."""
        if name not in who.tools:
            return fail(f"the tool {name} is not allowed for {who.name}")
        if name != "file_note":
            return note_tools.call_tool(name, args)
        try:
            # Step 7: Preserve attribution to the end: mark every point of the note that no finding stands behind.
            #
            #   Dana Cole checks each point of the note before she approves. A point with a made-up source, or with none, looks just as solid as one from the city damage register. She needs to see which points lead back to a finding that really came back, and which nothing supports.
            #
            #   Good practice: check in code that each point of a final document traces to a source that really came back, and mark the rest, because Claude can write a source that doesn't exist.
            #   Bad practice: trusting the sources the writer typed: a made-up or missing source looks as solid as a real one, and the person who approves can't tell them apart.
            #
            #   So when the writer files the note, code compares each point's source and date with the findings and stores the answer with the point: subagent_tool(who, name, args) does it for file_note.
            # traced(point, findings) is True only when a finding that came back has the same source and date as the point.
            points = [{"text": p["text"], "source": p.get("source"), "date": p.get("date"), "traced": traced(p, self.findings)}
                      for p in args["points"]]
            # store.file_note(claim_id, points) files the note with each point's traced mark, for the person who approves.
            filed = store.file_note(self.claim_id, points)
            self.log(f"[7] the note has {len(points)} points, {sum(p['traced'] for p in points)} lead back to a finding")
            return ok(filed)
        # A note in the wrong shape is not filed, and the writer gets the reason back.
        except (KeyError, TypeError, ValueError) as problem:
            return fail(f"the note was not filed: {problem}")

    def filed(self) -> dict:
        """The writer has done its job when the note is in the backend, whatever its last message says."""
        if note := store.NOTES.get(self.claim_id):
            return ok({"subagent": "note-writer", "filed": len(note["points"])})
        return failure("unfinished", "note-writer ended without filing a note", retryable=True, subagent="note-writer")


def result_of(claim_id: str) -> str:
    """What the person who approves really gets, read from the backend."""
    if claim_id not in store.NOTES:
        return store.outcome(claim_id)
    points = store.NOTES[claim_id]["points"]
    return f"a note with {len(points)} point{'s' * (len(points) != 1)}, {sum(p['traced'] for p in points)} with a source"


def main() -> None:
    from claude_env import get_client
    from demo.approval_request import CLAIM_ID, SCRIPT
    from explain import explained
    from subagents import old_team

    say = explained({
        1: "A definition: when to use the subagent, how it works, and the tools of its one job.",
        2: "The coordinator starts subagents with a tool, so Agent (once called Task) must be on its list.",
        3: "Subagents that don't need each other's findings go into one reply. The results go back together.",
        4: "A subagent starts with an empty history. All it knows is the prompt of this call.",
        5: "Claim, source and date come back as fields of their own, and code checks that. An unknown date is null.",
        6: "The writer can't see what the others found. Before it starts, code checks that its prompt has it all.",
        7: "Each point must name the source and date of a finding that came back. Code marks one that doesn't.",
    })
    client = get_client(SCRIPT)
    claim = store.claim(CLAIM_ID)
    print(f"{CLAIM_ID}: {claim['what']}, ${claim['amount']:,.2f}\n"
          f"{store.approver('storm')['approver']} wants a note that she can check, then she decides.")

    if not LIVE:  # the problem first: the same request in three earlier versions, on scripted replies
        print("\nBEFORE: three earlier versions")
        for mistake, version in old_team.VERSIONS.items():
            store.reset()
            print(f"  {mistake}:\n    {version(client, CLAIM_ID)}\n    result: {result_of(CLAIM_ID)}")

    store.reset()
    print("\nAFTER: findings travel as fields, and code checks them")
    desk = NoteDesk(client, CLAIM_ID, log=say)
    desk.write()
    print(f"    {sum(map(len, desk.replies))} subagents in {len(desk.replies)} replies\n    result: {result_of(CLAIM_ID)}")
    for number, point in enumerate(store.NOTES.get(CLAIM_ID, {}).get("points", []), 1):
        where = f"{point['source']}, {point['date'] or 'no date'}" if point["traced"] else "NO SOURCE"
        print(f"  {number}. {point['text']}\n     {where}")


if __name__ == "__main__":
    main()
