"""
A support agent that verifies the customer before any refund.

The rule is a hook in code, not a line in the prompt.
  - Offline, the run shows the problem first: no hook, a wrong refund.
  - Then the same message with the hook: only the verified customer.

Run:
  python -m agent.loop          scripted replies, no key needed
  python -m agent.loop --live   real Claude (key in .env)
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from agent.options import PREFIX, quiet
from claude_env import MODEL

MAX_ROUNDS = 10  # safety net only


@dataclass
class Run:
    """What happened in one conversation."""
    answer: str = ""
    finished: bool = False  # True only when Claude ended its turn normally
    calls: list[str] = field(default_factory=list)  # tools that Claude asked for, in order
    blocked: list[str] = field(default_factory=list)  # the ones a hook stopped


def use_tool(block, call_tool, hooks: dict) -> tuple[dict, bool]:
    """One tool call: the PreToolUse hooks for this tool, the tool, the PostToolUse hooks. Returns the result
    and whether a hook blocked the call. The events have the Agent SDK's fields, so the same hooks work there."""
    event = {"tool_name": PREFIX + block.name, "tool_input": block.input, "tool_use_id": block.id}

    def matching(kind: str) -> list:
        return [fn for pattern, fn in hooks.get(kind, []) if re.fullmatch(pattern, event["tool_name"])]

    for before in matching("PreToolUse"):
        choice = before({"hook_event_name": "PreToolUse", **event}).get("hookSpecificOutput", {})
        if choice.get("permissionDecision") == "deny":  # the tool never runs; Claude gets the reason instead
            return {"content": [{"type": "text", "text": choice.get("permissionDecisionReason", "Blocked.")}], "isError": True}, True
    result = call_tool(block.name, block.input)
    if not result["isError"]:
        for after in matching("PostToolUse"):
            after({"hook_event_name": "PostToolUse", "tool_response": result["content"], **event})
    return result, False


def run_agent(client, request: str, *, system: str, tools: list[dict], call_tool, hooks: dict | None = None, log=quiet) -> Run:
    """Loop until Claude ends its turn. `hooks` is the table agent/options.py builds; None means no hook at all."""
    messages = [{"role": "user", "content": request}]
    run = Run()
    for round_no in range(1, MAX_ROUNDS + 1):
        response = client.messages.create(model=MODEL, max_tokens=16000, system=system, tools=tools, messages=messages)
        messages.append({"role": "assistant", "content": response.content})

        # Step 2: Read stop_reason to see whether Claude asks for a tool.
        #   Why: asking is not running, so our code can still enforce a rule.
        #   - On "tool_use", the code below decides whether each tool runs.
        log(f"[2] round {round_no}: stop_reason = {response.stop_reason}")
        if response.stop_reason == "tool_use":
            results = []
            for block in (b for b in response.content if b.type == "tool_use"):
                log(f"    Claude asks for {block.name}({json.dumps(block.input)})")
                result, blocked = use_tool(block, call_tool, hooks or {})
                run.calls.append(block.name)
                # Step 5: Answer a blocked call with a tool_result marked is_error.
                #   Why: Claude reads the reason and makes the call that comes first.
                #   - Same tool_use_id as the call, like any other tool error.
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": result["content"], "is_error": result["isError"]})
                if blocked:
                    run.blocked.append(block.name)
                    log(f"[5] {block.name}: not run; the reason goes back as a tool_result, is_error")
            messages.append({"role": "user", "content": results})
            continue

        # Step 7: Leave the loop normally only on "end_turn".
        #   Why: any other stop_reason means Claude did not finish its turn.
        #   - The agent's words are no proof: main() reads the backend
        #     to see who really got the money.
        run.finished = response.stop_reason == "end_turn"
        run.answer = ("".join(b.text for b in response.content if b.type == "text") if run.finished
                      else f"[stopped early: {response.stop_reason}]")
        return run
    run.answer = "[stopped: round limit reached]"
    return run


def paid() -> str:
    """What the backend holds: every refund, and whether it went to the order's owner."""
    from backend import store

    lines = []
    for r in store.REFUNDS:
        owner = store.ORDERS[r["order_id"]]["customer_id"]
        verdict = "the order's owner" if owner == r["customer_id"] else f"WRONG CUSTOMER, the order is {owner}'s"
        lines.append(f"{r['refund_id']} ${r['amount']:.2f} to {r['customer_id']} for {r['order_id']}: {verdict}")
    return "; ".join(lines) or "nothing"


def main() -> None:
    from agent.options import hooks_for
    from agent.prompts import SYSTEM
    from backend import store
    from claude_env import LIVE, get_client
    from demo import refund_request as demo
    from explain import explained
    from hooks.verify_first import VerifyFirst
    from mcp_server.tools import TOOLS, call_tool

    say = explained({
        1: "The hook is tied to two tools by name. Only their calls pass through it; get_customer stays free.",
        2: "tool_use: Claude asks for a tool. Asking is not running, so the code can still stop the call.",
        3: "After get_customer the hook reads the tool's result. Only one match by email verifies a customer.",
        4: "Before the tool runs, the hook asks who is verified. Nobody: the call is denied, with the reason.",
        5: "A denied call still gets a tool_result, marked is_error, so Claude can read why and change course.",
        6: "With a verified customer the call runs, but only for that customer's own order and own id.",
        7: "The loop ended. Check the backend, not the agent's words: who was really paid?",
    })
    print(f"customer: {demo.REQUEST}\n")
    if not LIVE:  # the problem first: the same agent with no hook, on replies that skip the verification
        store.reset()
        run_agent(get_client(demo.WITHOUT_HOOK), demo.REQUEST, system=SYSTEM, tools=TOOLS, call_tool=call_tool)
        print("without the hook: Claude looks up the name, gets two people and refunds the first one")
        print(f"paid: {paid()}\n")
        print("the same message, now with the hook:")

    store.reset()
    guard = VerifyFirst(log=say)
    run = run_agent(get_client(demo.SCRIPT), demo.REQUEST, system=SYSTEM, tools=TOOLS, call_tool=call_tool,
                    hooks=hooks_for(guard, log=say), log=say)
    say(f"[7] with the hook, paid: {paid()}")
    say(f"[7] calls blocked: {', '.join(run.blocked) or 'none'}")
    print(f"answer: {run.answer}")


if __name__ == "__main__":
    main()
