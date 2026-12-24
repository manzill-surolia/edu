"""
The agent loop: stop_reason decides what the support agent does next.

Claude asks for tools; this loop runs them and sends the results back.
  - It stops when Claude ends its turn; any other stop is reported.
  - The hooks around each tool take the Agent SDK's PreToolUse and
    PostToolUse dicts, so one hook works in both.

Run:
  python -m agent.loop          scripted replies, no key needed
  python -m agent.loop --live   real Claude (key in .env)
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from claude_env import MODEL

MAX_ROUNDS = 12  # safety net only
PREFIX = "mcp__support__"  # the Agent SDK and Claude Code name an MCP tool mcp__<server>__<tool>


@dataclass
class Run:
    """What happened in one conversation."""
    answer: str = ""
    finished: bool = False  # True only when Claude ended its turn normally
    calls: list[str] = field(default_factory=list)  # tools that Claude asked for, in order


def quiet(line: str) -> None:
    """The default log: say nothing."""


def short_name(tool_name: str) -> str:
    return tool_name.removeprefix(PREFIX)


def use_tool(block, call_tool, before_tool, after_tool) -> dict:
    """One tool call: hook before, the tool itself, hook after.

    The hooks take and return the Agent SDK's PreToolUse and PostToolUse
    dicts, so a hook written for this loop also works in the SDK.
    """
    event = {"tool_name": PREFIX + block.name, "tool_input": block.input, "tool_use_id": block.id}
    if before_tool:
        choice = before_tool({"hook_event_name": "PreToolUse", **event}).get("hookSpecificOutput", {})
        if choice.get("permissionDecision") == "deny":  # the tool never runs; Claude gets the reason
            return {"content": [{"type": "text", "text": choice.get("permissionDecisionReason", "Blocked.")}], "isError": True}
    result = call_tool(block.name, block.input)
    if after_tool and not result["isError"]:
        change = after_tool({"hook_event_name": "PostToolUse", "tool_response": result["content"], **event})
        new = change.get("hookSpecificOutput", {}).get("updatedToolOutput")
        if new is not None:
            result = {"content": new, "isError": False}
    return result


def run_agent(client, request: str, *, system: str, tools: list[dict], call_tool,
              before_tool=None, after_tool=None, log=quiet) -> Run:
    """Loop until Claude ends its turn. call_tool(name, input) returns {"content": [...], "isError": bool}."""
    # Step 1: Start the conversation with the customer's message.
    #   Why: the API keeps nothing between calls; this list is the whole memory.
    #   - The list is sent again, in full, every round.
    messages = [{"role": "user", "content": request}]
    log(f"[1] customer: {request}")

    run, resends = Run(), 0
    for round_no in range(1, MAX_ROUNDS + 1):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=system, tools=tools, messages=messages)
        if response.stop_reason == "schema_enforcement_failed" and resends == 0:
            resends += 1  # the reply broke a strict schema: throw it away, run nothing, ask once more
            continue

        # Step 2: Read stop_reason, not the text, to see what Claude wants.
        #   Why: one reply often holds a sentence and a tool call at once.
        #   - "tool_use" means Claude is waiting for tool results.
        #   - The assistant turn goes back into the history unchanged,
        #     tool_use blocks included.
        messages.append({"role": "assistant", "content": response.content})
        log(f"[2] round {round_no}: stop_reason = {response.stop_reason}")

        if response.stop_reason == "tool_use":
            results = []
            # Step 3: Run every tool Claude asked for in this reply.
            #   Why: Claude may ask for several tools at once.
            #   - Each result carries the id of its request.
            #   - A failure goes back too, marked is_error.
            for block in (b for b in response.content if b.type == "tool_use"):
                result = use_tool(block, call_tool, before_tool, after_tool)
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": result["content"], "is_error": result["isError"]})
                run.calls.append(block.name)
                log(f"[3]   {block.name}({json.dumps(block.input)}) -> {'error' if result['isError'] else 'ok'}")

            # Step 4: Send all the results back in one user message, then loop again.
            #   Why: Claude can then reason about what it just learned.
            messages.append({"role": "user", "content": results})
            log(f"[4]   {len(results)} result(s) sent back")
            continue

        # Step 5: Stop on "end_turn"; report any other reason as unfinished.
        #   Why: max_tokens or a refusal must not be passed off as an answer.
        #   - "end_turn" is the only normal way out.
        run.finished = response.stop_reason == "end_turn"
        run.answer = ("".join(b.text for b in response.content if b.type == "text") if run.finished
                      else f"[stopped early: {response.stop_reason}]")
        log(f"[5] answer: {run.answer}")
        return run
    run.answer = "[stopped: round limit reached]"
    log(f"no answer: {run.answer}")
    return run


def main() -> None:
    from agent.prompts import SYSTEM
    from claude_env import get_client
    from demo import loop_replies
    from explain import explained
    from mcp_server.server import TOOLS, call_tool

    say = explained({
        1: "The customer's message opens the conversation. The API keeps nothing, so the code sends all of it again each round.",
        2: "Look at stop_reason, not at the text. tool_use means Claude is waiting for results, so the loop goes on.",
        3: "Claude only asks. Your code runs the tool, and there can be several in one reply.",
        4: "All results go back in one message. Then Claude decides what to do next.",
        5: "end_turn means Claude is finished, so the loop stops. Any other reason is reported as unfinished.",
    })
    run_agent(get_client(loop_replies.SCRIPT), loop_replies.REQUEST, system=SYSTEM, tools=TOOLS, call_tool=call_tool, log=say)


if __name__ == "__main__":
    main()
