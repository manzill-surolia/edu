"""
The one agent loop of this project: the coordinator and every subagent run on it.

An agent knows its system prompt, its tools and its own list of messages. Every
talk() starts a new list with a single message, so nothing passes from one agent to
another by itself. What a subagent should know, its caller writes down.
"""

from __future__ import annotations

import json
import textwrap

from claude_env import MODEL

MAX_ROUNDS = 12  # safety net only


class AgentStopped(RuntimeError):
    """The agent ended without an answer. `kind` names the failure for code: the stop_reason ("refusal",
    "max_tokens" ...), "round_limit", "bad_output" or "no_research". The message says it in words."""

    def __init__(self, message: str, kind: str):
        super().__init__(message)
        self.kind = kind


def quiet(line: str) -> None:
    """The default log: say nothing."""


def wrap(value: str, indent: int) -> str:
    """Text in short lines, for the terminal on the web page."""
    return textwrap.fill(value, 56, initial_indent=" " * indent, subsequent_indent=" " * indent, break_on_hyphens=False)


def last_text(response) -> str:
    return next((b.text for b in reversed(response.content) if b.type == "text"), "")


def tool_result(call, content, failed: bool = False) -> dict:
    """The answer to one tool call. The id says which call it belongs to; is_error says that it failed."""
    body = content if isinstance(content, str) else json.dumps(content)
    return {"type": "tool_result", "tool_use_id": call.id, "content": body, "is_error": failed}


def json_format(schema: dict) -> dict:
    """The output_config that makes Claude's final reply match a schema."""
    return {"format": {"type": "json_schema", "schema": schema}}


def read_json(output: str) -> dict:
    """The final reply as data. After a normal end of turn the schema guarantees that this works."""
    try:
        return json.loads(output)
    except ValueError:
        raise AgentStopped(f"the reply is not JSON: {output[:60]!r}", "bad_output") from None


def talk(client, system: str, tools: list[dict], prompt: str, run_calls, **extra) -> str:
    """One agent's conversation, from its first message to its final text. run_calls(calls) returns a result for
    every tool call of one reply; `extra` goes to the API as it is (tool_choice, output_config)."""
    messages = [{"role": "user", "content": prompt}]
    if tools:
        extra["tools"] = tools
    for _ in range(MAX_ROUNDS):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=system, messages=messages, **extra)
        if response.stop_reason == "tool_use":
            calls = [b for b in response.content if b.type == "tool_use"]
            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": run_calls(calls)})  # all results in ONE message
        elif response.stop_reason == "end_turn":
            return last_text(response)
        elif response.stop_reason != "schema_enforcement_failed":  # that one: discard the reply and ask again
            raise AgentStopped(f"stopped early: {response.stop_reason}", response.stop_reason)
    raise AgentStopped("round limit reached", "round_limit")
