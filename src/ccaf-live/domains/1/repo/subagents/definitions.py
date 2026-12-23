"""
D1.3 · The four subagents of the approval note: what each one is for, how it works, what it may use

A definition has the parts of the Agent SDK's AgentDefinition (subagents/sdk_team.py hands them over as they are) and of a
file in .claude/agents/. The coordinator reads `description` and nothing else. The subagent reads `prompt`, and then the
one message that the coordinator writes for it.
"""

from __future__ import annotations

from dataclasses import replace

from coordinator.team import RULES, TEAM, Subagent
from subagents.findings import FORMAT


def with_format(who: Subagent) -> Subagent:
    """One of the risk desk's subagents, that now sends its findings back as fields."""
    return replace(who, prompt=who.prompt + FORMAT)


# Step 1: A definition is a description, a prompt and the tools of one job. No researcher can file the
# note, the writer can't search, and none of them has the Agent tool, so only the coordinator starts others.
NOTE_TEAM = {who.name: who for who in [
    with_format(TEAM["incident-search"]),
    with_format(TEAM["policy-analysis"]),
    Subagent(name="shop-check",
             description="reads what the trade register has on the shop that sent the invoice. For every claim with a repair "
                         "invoice. It knows nothing about the damage or the policy.",
             prompt="You check repair shops for an insurer. Report every entry the register has on the shop, old ones too, "
                    "each with its date. If there is none, say so." + RULES + FORMAT,
             tools=("read_shop",),
             if_it_fails="A note without the shop is possible. Tell note-writer that the shop was not checked."),
    Subagent(name="note-writer",
             description="writes the approval note and files it. Start it last, in a later reply than the researchers: it can't "
                         "search, so it needs all of their findings in its prompt.",
             prompt="You write approval notes for an insurer. A person decides from your note and checks every point, so "
                    "write one point per finding, for and against paying. Copy its source and date as they are. A point that "
                    "no finding supports has source null: never guess one. Say so when a finding is not certain. File the "
                    "note with file_note, then say in one sentence that it is filed." + RULES,
             tools=("file_note",),
             if_it_fails="Start it once more. If it fails again, give the claim to a person."),
]}
RESEARCHERS = [name for name in NOTE_TEAM if name != "note-writer"]
