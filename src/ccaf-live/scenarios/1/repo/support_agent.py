"""
The agent loop of S1.1 as a function, so the later pages can add to it instead of repeating it.

What is new compared with S1.1: tools are called the MCP way (a result with content and isError), and two
optional hooks run around each call. They take and return the same dicts as the Agent SDK's PreToolUse and
PostToolUse hooks, so a hook written for these pages also works in the SDK (S1.3 shows that).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from claude_env import MODEL

MAX_ROUNDS = 12  # safety net only, as in S1.1
PREFIX = "mcp__support__"  # the Agent SDK names an MCP tool mcp__<server>__<tool>


@dataclass
class Run:
    """What happened in one conversation."""
    answer: str = ""
    finished: bool = False  # True only when Claude ended its turn normally
    calls: list[str] = field(default_factory=list)  # tools that Claude asked for, in order


def tool_error(message: str) -> dict:
    return {"content": [{"type": "text", "text": message}], "isError": True}


def short_name(tool_name: str) -> str:
    return tool_name.removeprefix(PREFIX)


def read_result(response) -> dict:
    """The JSON object inside a tool result. {} when it holds plain text or nothing."""
    if isinstance(response, dict) and "content" in response:
        response = response["content"]
    if isinstance(response, list):
        response = "".join(b.get("text", "") for b in response if isinstance(b, dict))
    try:
        data = json.loads(response) if isinstance(response, str) else response
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def use_tool(block, call_tool, before_tool, after_tool) -> dict:
    """One tool call: hook before, the tool itself, hook after."""
    event = {"tool_name": PREFIX + block.name, "tool_input": block.input, "tool_use_id": block.id}
    if before_tool:
        choice = before_tool({"hook_event_name": "PreToolUse", **event}).get("hookSpecificOutput", {})
        if choice.get("permissionDecision") == "deny":  # the tool never runs; Claude gets the reason
            return tool_error(choice.get("permissionDecisionReason", "Blocked."))
    result = call_tool(block.name, block.input)
    if after_tool and not result["isError"]:
        change = after_tool({"hook_event_name": "PostToolUse", "tool_response": result["content"], **event})
        new = change.get("hookSpecificOutput", {}).get("updatedToolOutput")
        if new is not None:
            result = {"content": new, "isError": False}
    return result


def run_agent(client, request: str, *, system: str, tools: list[dict], call_tool, before_tool=None, after_tool=None) -> Run:
    """Loop until Claude ends its turn. call_tool(name, input) returns {"content": [...], "isError": bool}."""
    messages = [{"role": "user", "content": request}]
    run, resends = Run(), 0
    for _ in range(MAX_ROUNDS):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=system, tools=tools, messages=messages)
        if response.stop_reason == "schema_enforcement_failed" and resends == 0:
            resends += 1  # the reply broke a strict schema: throw it away, run nothing, ask once more
            continue
        if response.stop_reason not in ("tool_use", "end_turn"):  # refusal, max_tokens, ...
            run.answer = f"[stopped early: {response.stop_reason}]"
            return run
        messages.append({"role": "assistant", "content": response.content})
        if response.stop_reason == "end_turn":
            run.answer = "".join(b.text for b in response.content if b.type == "text")
            run.finished = True
            return run
        results = []
        for block in response.content:
            if block.type == "tool_use":
                run.calls.append(block.name)
                result = use_tool(block, call_tool, before_tool, after_tool)
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": result["content"], "is_error": result["isError"]})
        messages.append({"role": "user", "content": results})
    run.answer = "[stopped: round limit reached]"
    return run
