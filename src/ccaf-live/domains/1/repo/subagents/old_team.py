"""
D1.3 · The approval note as it was tried first: three versions, each with one mistake in how subagents are started

Kept to compare with subagents/approval_note.py on the same claim; the tests hold what each one does wrong. No real note
is written with them. Each returns a line that says what it did; the note itself is in the backend.
"""

from __future__ import annotations

from dataclasses import replace
from functools import partial

from coordinator.team import run_subagent
from subagents.approval_note import NoteDesk
from subagents.definitions import NOTE_TEAM, RESEARCHERS
from subagents.findings import FORMAT
from tools import note_tools
from tools.claim_tools import read_result

# WRONG: neither this prompt nor the tool's text says that a subagent sees only its prompt, or that several can start at once
OLD_SYSTEM = "You prepare approval notes. Delegate the research to your subagents, then have note-writer write the note."
OLD_AGENT_TOOL = "Spawn a subagent to handle a part of the work."

# WRONG: no format in the researchers' definitions, so their findings come back as sentences
OLD_TEAM = NOTE_TEAM | {name: replace(NOTE_TEAM[name], prompt=NOTE_TEAM[name].prompt.removesuffix(FORMAT))
                        for name in RESEARCHERS}


class OldDesk(NoteDesk):
    """The desk without its two checks: of what comes back, and of what the writer is given."""

    def __init__(self, client, claim_id: str, system: str):
        super().__init__(client, claim_id, team=OLD_TEAM, system=system)
        self.tools[0] = self.tools[0] | {"description": OLD_AGENT_TOOL}
        self.said: dict[str, str] = {}  # subagent -> its last message

    def start(self, name: str, prompt: str) -> dict:
        self.prompts[name] = prompt
        who = self.team[name]
        result, _ = run_subagent(self.client, who, prompt, partial(self.subagent_tool, who), note_tools.NOTE_TOOLS)
        self.said[name] = str(read_result(result["content"]).get("findings"))
        return result  # WRONG: nobody looks at what came back, or whether the writer's prompt has it


def agent_tool_missing(client, claim_id: str) -> str:
    desk = NoteDesk(client, claim_id, allowed_tools=("hand_to_person",))  # WRONG: it is told to delegate, and has no Agent
    desk.write()
    return f"{sum(map(len, desk.replies))} calls refused, {len(desk.prompts)} subagents started"


def nothing_passed_on(client, claim_id: str) -> str:
    desk = OldDesk(client, claim_id, OLD_SYSTEM)
    desk.write()
    return (f"{len(desk.prompts)} subagents in {len(desk.replies)} replies, one after the other\n"
            f"    the writer was told: \"{desk.prompts['note-writer'].splitlines()[-1]}\"")


def retold_in_sentences(client, claim_id: str) -> str:
    """The coordinator now knows that it must pass the findings on. It got sentences, so it passes on sentences."""
    desk = OldDesk(client, claim_id, OLD_SYSTEM + " A subagent sees only its prompt: tell note-writer what the others found.")
    desk.write()
    said = desk.said["shop-check"].splitlines()[0]
    told = next((line for line in desk.prompts["note-writer"].splitlines() if line and said.startswith(line)), "nothing")
    return f"shop-check said: \"{said}\"\n    the writer was told: \"{told}\""


VERSIONS = {
    "Agent is not on the coordinator's list": agent_tool_missing,
    "the coordinator isn't told that a subagent sees only its prompt": nothing_passed_on,
    "the findings are passed on, retold in sentences": retold_in_sentences,
}
