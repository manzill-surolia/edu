"""
C3.4 · The loop that runs one subagent, in a conversation of its own

What the subagent reads and thinks stays in `messages` here. The program decides what leaves this conversation:
before the fix it is all of it, after the fix a compact hand-over (session/compact.py).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from claude_env import MODEL

AGENTS = Path(__file__).resolve().parents[1] / ".claude" / "agents"
MAX_ROUNDS = 12  # safety net only


def quiet(line: str) -> None:
    """The default log: say nothing."""


def nothing_left() -> str:
    """The default check: the subagent may end whenever it wants."""
    return ""


def system_prompt(name: str) -> str:
    """The text of .claude/agents/<name>.md below its fields. Claude Code uses the same file."""
    return re.split(r"^---\n", (AGENTS / f"{name}.md").read_text(encoding="utf-8"), maxsplit=2, flags=re.M)[2].strip()


@dataclass
class Conversation:
    messages: list[dict] = field(default_factory=list)  # everything: pages, thoughts, tool calls, findings
    reply: dict = field(default_factory=dict)  # its last reply, read as JSON; {} when there is none
    stopped: str = ""  # why it ended early; empty when it ended normally


def tool_result(block, result: dict) -> dict:
    return {"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(result, ensure_ascii=False),
            "is_error": result.get("isError", False)}


def run_subagent(client, name: str, task: str, *, tools: list[dict], call, schema: dict, unfinished=nothing_left) -> Conversation:
    """`task` is all the subagent knows. `call(name, args)` runs a tool. `schema` is the format of its last reply.
    `unfinished()` says what is still to do when it wants to end; it is told once."""
    request = {"model": MODEL, "max_tokens": 16000, "system": system_prompt(name), "tools": tools,
               "output_config": {"format": {"type": "json_schema", "schema": schema}}}
    done, reminded = Conversation([{"role": "user", "content": task}]), False
    for _ in range(MAX_ROUNDS):
        response = client.messages.create(**request, messages=list(done.messages))
        if response.content:
            done.messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason == "tool_use":
            results = [tool_result(block, call(block.name, block.input if isinstance(block.input, dict) else {}))
                       for block in response.content if block.type == "tool_use"]
            done.messages.append({"role": "user", "content": results})
            continue
        if response.stop_reason != "end_turn":  # cut off or refused. What it has saved is still there
            done.stopped = response.stop_reason
            return done
        if not reminded and (todo := unfinished()):
            reminded = True
            done.messages.append({"role": "user", "content": todo})
            continue
        done.reply = as_json([block.text for block in response.content if block.type == "text"])
        return done
    done.stopped = "round limit"
    return done


def as_json(texts: list[str]) -> dict:
    """The JSON object in the last text block. {} when there is none."""
    try:
        data = json.loads(texts[-1]) if texts else {}
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}
