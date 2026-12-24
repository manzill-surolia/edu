"""
The agent loop that every job shares: run what Claude asks for until stop_reason is "end_turn"

Scenario 1 is about this loop. Here it carries the coding tools of agent/coding_tools.py, and agent/boilerplate.py
puts hooks around the tools that write. agent/sdk_agent.py is the same thing on the Claude Agent SDK, which runs the loop for you.
"""

from __future__ import annotations

import json
from typing import Callable, NamedTuple

from claude_env import MODEL


class Hooks(NamedTuple):
    """Code around some of the tools. Both functions take and return the same dicts as the Agent SDK's hooks."""
    matcher: str  # which tools, written as in the SDK: "Write|Edit"
    before: Callable[[dict], dict]  # PreToolUse: may refuse the call
    after: Callable[[dict], dict]  # PostToolUse: may add something for Claude to read


def use_tool(name: str, args: dict, functions: dict, hooks: Hooks | None) -> str:
    """One tool call: hook before, the tool itself, hook after. Raises when the call fails or is refused."""
    watched = hooks if hooks and name in hooks.matcher.split("|") else None
    event = {"tool_name": name, "tool_input": args}
    if watched:
        said = watched.before({"hook_event_name": "PreToolUse", **event})
        choice = said.get("hookSpecificOutput", {})
        if choice.get("permissionDecision") == "deny":  # the tool never runs; Claude gets the reason
            raise PermissionError(choice["permissionDecisionReason"])
    output = functions[name](**args)
    output = output if isinstance(output, str) else json.dumps(output)
    if watched:
        said = watched.after({"hook_event_name": "PostToolUse", "tool_response": output, **event})
        extra = said.get("hookSpecificOutput", {}).get("additionalContext")
        output += f"\n{extra}" if extra else ""  # Claude reads it right behind the tool's own result
    return output


def run_agent(client, messages: list, system: str, tools: list[dict], functions: dict, *,
              hooks: Hooks | None = None, on_call=None, max_rounds: int = 25) -> str:
    """Loop until Claude ends its turn, and return its answer.

    `messages` is changed in place, so the caller keeps the history. `functions` maps a tool name to the
    function that runs it. on_call(round, name, input, output) prints or records each call."""
    for round_no in range(1, max_rounds + 1):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=system, tools=tools, messages=messages)
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason == "end_turn":
            return "".join(b.text for b in response.content if b.type == "text")
        if response.stop_reason != "tool_use":  # max_tokens, refusal...: a tool call may be cut off, so run nothing
            return f"[stopped early: {response.stop_reason}]"
        results = []
        for block in (b for b in response.content if b.type == "tool_use"):
            try:
                output, failed = use_tool(block.name, block.input, functions, hooks), False
            except Exception as exc:  # noqa: BLE001 - every failure goes back to Claude as a result it can read
                output, failed = f"Error: {exc}", True
            if on_call:
                on_call(round_no, block.name, block.input, output)
            results.append({"type": "tool_result", "tool_use_id": block.id, "content": output, "is_error": failed})
        messages.append({"role": "user", "content": results})
    return "[stopped: round limit reached]"
