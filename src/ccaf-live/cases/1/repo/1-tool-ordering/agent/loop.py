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

        # Step 2: Check stop reason: on tool_use, execute tools, applying hook enforcement.
        #
        #   Claude never runs a tool itself. When it wants one, it ends its reply with stop_reason "tool_use" and a tool_use block, for example process_refund for order A-2002, and then waits. Asking is not running: until our code makes the call, nothing has been paid, so this is the moment a rule in code can still say no.
        #
        #   Good practice: Read stop_reason after every reply, and on "tool_use" run the requested tools in your own code: Claude only asks, so that is where a check can still say no.
        #   Bad practice: Running every tool Claude asks for at once, with no check in between: a wrong process_refund call is paid the moment Claude asks for it.
        #
        #   So the loop reads stop_reason after every reply and, on "tool_use", hands each requested call to use_tool(block, call_tool, hooks), which runs the hooks around the tool.
        # The run prints every round's stop_reason, so you can follow the loop.
        log(f"[2] round {round_no}: stop_reason = {response.stop_reason}")
        # Only "tool_use" means Claude is waiting for tool results; every other stop_reason goes on to Step 7.
        if response.stop_reason == "tool_use":
            # One reply can ask for several tools, so their results are collected here and sent back together.
            results = []
            for block in (b for b in response.content if b.type == "tool_use"):
                log(f"    Claude asks for {block.name}({json.dumps(block.input)})")
                # use_tool(block, call_tool, hooks) runs the PreToolUse hooks, the tool, then, if it worked, the PostToolUse hooks; no hooks, no checks.
                result, blocked = use_tool(block, call_tool, hooks or {})
                run.calls.append(block.name)
                # Step 5: Return the blocked call to the model as an error result.
                #
                #   Every tool_use block must get a tool_result back, even when the tool never ran. If the hook stopped process_refund because nobody is verified, Claude still has to hear that, and why, or it could tell the customer the refund went through. The reason ("Call get_customer with the email the customer wrote from") says which call to make first.
                #
                #   Good practice: Answer every denied call with a tool_result, is_error true and a reason that names the call to make first, because the API needs a result for every tool_use.
                #   Bad practice: Dropping a denied call with no tool_result: the API refuses the next request; a bare "error" with no reason leaves Claude guessing what to do next.
                #
                #   So a denied call goes back like any failed tool: a tool_result with the call's tool_use_id, the hook's reason as content and is_error true, in run_agent(client, request, ...).
                # The same tool_use_id ties this result to Claude's call, and is_error says the call did not succeed.
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": result["content"], "is_error": result["isError"]})
                # run.blocked keeps the names of the calls a hook stopped, so main() can show them at the end.
                if blocked:
                    run.blocked.append(block.name)
                    log(f"[5] {block.name}: not run; the reason goes back as a tool_result, is_error")
            # One user turn answers every tool_use block from this response; then the loop asks Claude again.
            messages.append({"role": "user", "content": results})
            continue

        # Step 7: Count the run as done only when the agent finished without needing more tools: stop_reason "end_turn".
        #
        #   Any other stop_reason, such as "max_tokens" (the reply hit its length limit), means Claude did not finish its turn, so its text is not a finished answer. And even a finished answer like "The blender is refunded" is only words: main() calls paid(), which reads the refunds in backend/store.py, to see who was really paid.
        #
        #   Good practice: Count a run as finished only on stop_reason "end_turn", and check what really happened in your own system, not in Claude's final words.
        #   Bad practice: Taking any reply without a tool call as the answer: a "max_tokens" stop is cut off, and "The refund is done" proves nothing until the backend shows it.
        #
        #   So the loop stops on any reply that asks for no tool, but sets run.finished True only on "end_turn" and saves any other reason as "[stopped early: ...]", in run_agent(client, request, ...).
        # Only "end_turn" means Claude ended its turn by itself.
        run.finished = response.stop_reason == "end_turn"
        # A finished turn's text is the answer; otherwise the answer says why the loop stopped.
        run.answer = ("".join(b.text for b in response.content if b.type == "text") if run.finished
                      else f"[stopped early: {response.stop_reason}]")
        return run
    # MAX_ROUNDS (10) is only a safety net: a conversation that never ends is stopped with this note.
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
        1: "The check runs before lookup_order and process_refund; get_customer is never blocked, its result is read after.",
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
