"""
C3.5 · The loop that runs one subagent, in a conversation of its own

A subagent sees its system prompt and one message, nothing else. Several of these loops can run at the same time, because
none of them reads or changes what another one has.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from claude_env import MODEL

AGENTS = Path(__file__).resolve().parents[1] / ".claude" / "agents"
MAX_ROUNDS = 8  # safety net only


@dataclass
class Result:
    """What one subagent brings back."""
    findings: list[dict] = field(default_factory=list)  # from web-search
    report: dict | None = None  # from synthesis
    stopped: str = ""  # why there is no result; empty when it did its job
    seconds: int = 0  # pretend time, for the scripted run


def system_prompt(name: str) -> str:
    """The text of .claude/agents/<name>.md below its fields. Claude Code uses the same file."""
    return re.split(r"^---\n", (AGENTS / f"{name}.md").read_text(encoding="utf-8"), maxsplit=2, flags=re.M)[2].strip()


def obj(**fields: dict) -> dict:
    """A JSON schema for an object with exactly these fields."""
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def run_subagent(client, name: str, prompt: str, schema: dict, tools: list[dict] | None = None, use_tool=None) -> tuple[dict, str]:
    """Returns its last message, read as JSON, and why there is none ("" when there is one)."""
    request = {"model": MODEL, "max_tokens": 16000, "system": system_prompt(name),
               "output_config": {"format": {"type": "json_schema", "schema": schema}}} | ({"tools": tools} if tools else {})
    messages = [{"role": "user", "content": prompt}]
    for _ in range(MAX_ROUNDS):
        response = client.messages.create(**request, messages=messages)
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason != "tool_use":
            break
        results = []
        for block in (b for b in response.content if b.type == "tool_use"):
            data, failed = use_tool(block.name, block.input)
            results.append({"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(data), "is_error": failed})
        messages.append({"role": "user", "content": results})

    if response.stop_reason != "end_turn":  # cut off or refused: not a result, whatever it says
        return {}, "round limit" if response.stop_reason == "tool_use" else response.stop_reason
    texts = [b.text for b in response.content if b.type == "text"]
    try:
        reply = json.loads(texts[-1]) if texts else None  # the JSON is in the last text block
    except ValueError:
        reply = None
    return (reply, "") if isinstance(reply, dict) else ({}, "no result in its last message")


def rows(reply: dict, key: str) -> list[dict]:
    """The entries of a list in a reply. A reply that isn't as asked has none."""
    listed = reply.get(key)
    return [row for row in listed if isinstance(row, dict)] if isinstance(listed, list) else []
