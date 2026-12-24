"""
The four subagents of the approval note: purpose, method and tools.

A definition has the parts of the Agent SDK's AgentDefinition
and of a file in .claude/agents/.
  - subagents/sdk_team.py hands them to the SDK as they are.
  - The coordinator reads `description` and nothing else.
  - A subagent reads `prompt`, then the one message the coordinator writes.
"""

from __future__ import annotations

from dataclasses import replace

from coordinator.team import RULES, TEAM, Subagent
from subagents.findings import FORMAT


def with_format(who: Subagent) -> Subagent:
    """One of the risk desk's subagents, that now sends its findings back as fields."""
    return replace(who, prompt=who.prompt + FORMAT)


# Step 1: Write each subagent's AgentDefinition configuration: a description, a system prompt, tool restrictions.
#
#   A subagent type is set up once, in a definition, and used each time it is started. The description tells the coordinator when to pick it ("For every claim with a repair invoice"), the system prompt tells the subagent how to work, and the tool restrictions keep it to one job: shop-check can read the trade register and nothing else, and note-writer can file the note but can't search.
#
#   Good practice: give each subagent a description saying when to use it, a prompt saying how to work, and only the tools its job needs; the coordinator picks by the description.
#   Bad practice: leaving tools out of an AgentDefinition: in the Agent SDK it then inherits every tool, so a writer meant only to file a note can search too.
#
#   So each subagent is a Subagent(name, description, prompt, tools, if_it_fails), the parts of the Agent SDK's AgentDefinition, and none has the Agent tool, so only the coordinator starts others: NOTE_TEAM holds the four.
NOTE_TEAM = {who.name: who for who in [
    # with_format(who) reuses two subagents of the risk desk, with FORMAT added to their prompt so findings come back as fields.
    with_format(TEAM["incident-search"]),
    with_format(TEAM["policy-analysis"]),
    # shop-check's only tool is read_shop: it reads what the trade register has on the shop, and knows nothing of the damage.
    Subagent(name="shop-check",
             description="reads what the trade register has on the shop that sent the invoice. For every claim with a repair "
                         "invoice. It knows nothing about the damage or the policy.",
             prompt="You check repair shops for an insurer. Report every entry the register has on the shop, old ones too, "
                    "each with its date. If there is none, say so." + RULES + FORMAT,
             tools=("read_shop",),
             if_it_fails="A note without the shop is possible. Tell note-writer that the shop was not checked."),
    # note-writer's only tool is file_note: it can't search, so all it knows must be in the prompt it is started with.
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
# RESEARCHERS are the three that find things out; note-writer comes after them.
RESEARCHERS = [name for name in NOTE_TEAM if name != "note-writer"]
