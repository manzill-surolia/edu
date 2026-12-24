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

    # We define run_calls(): it runs all the calls of one reply and returns (-> list) their results; the findings are taken in when the whole reply is done, in the order of its calls.
    def run_calls(self, call_tool, calls: list) -> list[dict]:
        # We list the subagent_type of every Agent call in the reply: the subagents it asks for (the brackets are a short for loop).
        names = [str(call.input.get("subagent_type")) for call in calls if call.name == "Agent"]

        # If the reply asked for subagents, we add their list to self.replies, one list per reply of the coordinator.
        self.replies += [names] if names else []

        #   Good practice: ask the coordinator in its prompt to start independent subagents in the same reply, and have your code run those calls at the same time.

        #   Bad practice: starting one subagent per reply when none needs another's result: each waits for the one before, as in the second old version's 4 replies for 4 subagents.

        # Step 3:

        # We log how many calls the one reply holds (`'s' * (n > 1)` adds the s only for more than one) and the subagents, or the first call's tool name.
        self.log(f"[3] one reply, {len(calls)} call{'s' * (len(calls) > 1)}: {', '.join(names) or calls[0].name}")

        # side_by_side(call_tool, calls) gives each call a thread of its own with --live; the results keep the order of the calls.
        results = side_by_side(call_tool, calls)

        # If there was more than one call, we log that all the results go back in one message: run_agent() sends them to the coordinator as one user message.
        if len(calls) > 1:
            self.log(f"[3] {len(results)} results go back, in one message")

        # We go through the results that worked (the brackets make a generator, a short for loop).
        for result in (r for r in results if not r["isError"]):
            # We read the findings from the result with read_result() and get().
            found = read_result(result["content"]).get("findings")

            # We add them to self.findings when they are a list; old_team.py's researchers send sentences, which add nothing.
            self.findings += found if isinstance(found, list) else []

        # We return the results, in the order of the calls.
        return results

    #   Good practice: when a coordinator's job is to delegate, put the Agent tool on its allowed tools, because the model starts every subagent by calling that one tool.

    #   Bad practice: telling the coordinator to delegate but leaving Agent off its list, as the first old version does: it plans the whole note, and no subagent ever starts.

    # We define call_tool(): it runs the coordinator's two tools, Agent and hand_to_person, and returns (-> dict) a tool result.
    def call_tool(self, name: str, args: dict) -> dict:
        # Step 2:

        # If the tool is not in self.allowed_tools, we return fail() and nothing runs.
        if name not in self.allowed_tools:
            return fail(f"the tool {name} is not allowed for this agent")

        # We try to run the tool; a missing input or an unknown subagent raises KeyError.
        try:
            # If the tool is Agent, we start the subagent it names with the prompt the coordinator wrote, read by text_in().
            if name == "Agent":
                return self.start(text_in(args, "subagent_type"), text_in(args, "prompt"))

            # Any other allowed tool runs with claim_tools.call_tool(), with this desk's claim_id added to its input (`**` lays the input's keys into the new dict).
            return claim_tools.call_tool(name, {**args, "claim_id": self.claim_id})
        except KeyError as missing:
            # We return fail() with what was missing.
            return fail(f"the input has no {missing}, or it names no such subagent")

    # We define start(): it runs one subagent on the prompt of one Agent call and returns (-> dict) its result.
    def start(self, name: str, prompt: str) -> dict:
        # We look up the subagent's definition in self.team.
        who = self.team[name]

        # If it is the note-writer, we first check that its prompt holds every finding.
        if name == "note-writer":
            #   Good practice: paste every earlier finding, unchanged, into the prompt of a subagent that builds on them, and check in code before it starts that none is missing.

            #   Bad practice: "Write the note from what the others found", as in the second old version: the writer never saw those findings, so no point of its note has a source.

            # Step 6:

            # We find with left_out() the findings the prompt doesn't carry word for word, and count the findings so far.
            missing, so_far = left_out(self.findings, prompt), len(self.findings)

            # We log how many findings there are and how many the prompt holds.
            self.log(f"[6] findings so far: {so_far}, in the prompt for {name}: {so_far - len(missing)}")

            # If the prompt leaves out a finding, or comes before any are back, we refuse it: fail(message) says what is missing, as JSON text (json.dumps).
            if missing or not so_far:
                return fail(f"{name} did not start. Its prompt must hold every finding of the researchers, unchanged. "
                            f"Missing: {json.dumps(missing) if missing else 'all, because no findings are back yet'}")

        #   Good practice: write into each subagent's prompt everything it needs, the case's facts, the goal and what a good answer looks like, because that one message is all it starts with.

        #   Bad practice: a prompt like "check the shop on this claim" that points at things only the coordinator saw: the subagent has no claim file and works from guesses.

        # Step 4:

        # We log that the subagent gets one message, and its length (`:,` writes the number with commas).
        self.log(f"[4]   {name} gets 1 message, {len(prompt):,} characters")

        # We keep each prompt in self.prompts, so you can check later what a subagent was told.
        self.prompts[name] = prompt

        # run_subagent(client, who, prompt, call_tool, toolbox) starts a new history with the prompt as its only message; partial() fixes who as subagent_tool's first argument.
        result, _ = run_subagent(self.client, who, prompt, partial(self.subagent_tool, who), note_tools.NOTE_TOOLS)

        # If the note-writer filed a note or didn't fail, we return self.filed(): what the backend holds, whatever its last message says.
        if name == "note-writer" and (self.claim_id in store.NOTES or not result["isError"]):
            return self.filed()

        # We return an error as it is; otherwise as_fields() checks the researcher's last message and turns it into data (`if ... else`).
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

    # We define subagent_tool(): it runs the subagents' tools and returns (-> dict) a tool result; each subagent can use the ones in its own definition, and no others.
    def subagent_tool(self, who, name: str, args: dict) -> dict:
        # If the tool is not in the subagent's own who.tools, we return fail() and nothing runs.
        if name not in who.tools:
            return fail(f"the tool {name} is not allowed for {who.name}")

        # If the tool is not file_note, it only reads, so note_tools.call_tool(name, args) runs it.
        if name != "file_note":
            return note_tools.call_tool(name, args)

        # We try to file the note; a note in the wrong shape raises one of the errors below.
        try:
            #   Good practice: check in code that each point of a final document traces to a source that really came back, and mark the rest, because the model can write a source that doesn't exist.

            #   Bad practice: trusting the sources the writer typed: a made-up or missing source looks as solid as a real one, and the person who approves can't tell them apart.

            # Step 7:

            # We rebuild each point with its text, source and date, and traced(p, findings) marks whether its source and date belong to a finding that really came back.
            points = [{"text": p["text"], "source": p.get("source"), "date": p.get("date"), "traced": traced(p, self.findings)}
                      for p in args["points"]]

            # store.file_note(claim_id, points) files the note with each point's traced mark, for the person who approves.
            filed = store.file_note(self.claim_id, points)

            # We log how many points the note has and how many lead back to a finding (sum() counts the True marks).
            self.log(f"[7] the note has {len(points)} points, {sum(p['traced'] for p in points)} lead back to a finding")

            # We return ok() with what was filed.
            return ok(filed)
        except (KeyError, TypeError, ValueError) as problem:
            # A note in the wrong shape is not filed, and we return fail() with the reason for the writer.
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
