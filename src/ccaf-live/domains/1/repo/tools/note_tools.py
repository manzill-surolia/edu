"""
D1.3 · The tools of the approval note: Agent for the coordinator, one job's tools for each subagent

`Agent` takes what the Agent SDK's built-in tool of that name takes: subagent_type, description and prompt. The exam calls
it Task, its name until Claude Code 2.1.63. It is written out here, so you can see that `prompt` is all a subagent gets.
"""

from __future__ import annotations

from backend import risk_files
from tools import risk_tools
from tools.claim_tools import fail, ok, schema, text_in

TEXT = {"type": "string"}
TEXT_OR_NULL = {"type": ["string", "null"]}

NOTE_TOOLS = risk_tools.SUBAGENT_TOOLS | {t["name"]: t for t in [
    {"name": "read_shop",
     "description": "Read the trade register's entries on one repair shop, oldest first, each with its date. An empty list is an "
                    "answer: nothing is on record.",
     "input_schema": schema(shop={"type": "string", "description": "The shop's name as the claim has it"})},
    {"name": "file_note",
     "description": "File the approval note of the claim you were given, once. A person reads it and decides.",
     "input_schema": schema(points={"type": "array", "description": "One entry per finding", "items": schema(
         text={"type": "string", "description": "The point, in one sentence"},
         source=TEXT_OR_NULL | {"description": "Copied from the finding. null when no finding supports the point"},
         date=TEXT_OR_NULL | {"description": "Copied from the finding, null when it has none"})})},
]}


def coordinator_tools(team: dict) -> list[dict]:
    """What the coordinator can ask for. `team` is subagents/definitions.py's: name -> subagent."""
    return [
        {"name": "Agent",
         "description": "Start one subagent. It sees ONLY the prompt you write here: not this conversation, not what another "
                        "subagent found. It can't ask back, and returns one message. Subagents that don't need each other's "
                        "findings can be started in the same reply:\n"
                        + "\n".join(f"- {who.name}: {who.description}" for who in team.values()),
         "input_schema": schema(subagent_type={"type": "string", "enum": list(team)},
                                description={"type": "string", "description": "3 to 5 words, for the log"},
                                prompt={"type": "string", "description": "The claim file, the goal and what a good answer needs. "
                                        "For note-writer also every finding, unchanged"})},
        {"name": "hand_to_person",
         "description": "Give the claim to a person at the desk without a note, because one can't be written.",
         "input_schema": schema(reason=TEXT)},
    ]


def call_tool(name: str, args: dict) -> dict:
    """Run a tool that only reads. file_note belongs to one claim, so subagents/approval_note.py runs that one."""
    if name != "read_shop":
        return risk_tools.call_tool(name, args)
    try:
        shop = text_in(args, "shop")
    except KeyError as missing:
        return fail(f"the input has no {missing}")
    return ok({"shop": shop, "entries": risk_files.shop(shop)})
