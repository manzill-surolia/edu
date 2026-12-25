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


# run_agent(): asks the model, runs the tools it asks for through the hooks, and goes round until it ends its turn.
#   def run_agent(...)  makes a function with this name; main() runs it
#   client              the connection to the model, or scripted replies
#   request: str        input: the customer's message, "Hi, John ..."
#   *                   the inputs after it are given by name
#   system: str         input: the system prompt, SYSTEM
#   tools: list[dict]   input: the tools the model may ask for, TOOLS
#   call_tool           input: the function that runs one tool
#   hooks: dict | None  input: the table that hooks_for() builds
#   = None              when it is left out: no hook at all
#   log=quiet           where the log goes; quiet writes it nowhere
#   -> Run              returns a Run: answer, calls, blocked calls
def run_agent(client, request: str, *, system: str, tools: list[dict], call_tool, hooks: dict | None = None, log=quiet) -> Run:
    # We start the messages list with one user message: the customer's request.
    messages = [{"role": "user", "content": request}]

    # We make an empty Run(), which will keep the answer, whether the turn finished, the calls and the blocked calls.
    run = Run()

    # We go round at most MAX_ROUNDS (10) times; round_no counts 1, 2, 3 ... (range(1, MAX_ROUNDS + 1)).
    for round_no in range(1, MAX_ROUNDS + 1):
        # We send the system prompt, the tools and all the messages so far to the model with client.messages.create().
        #   client.messages.create(...)  sends it and waits for the reply
        #   model=MODEL                  which model answers
        #   max_tokens=16000             the reply's upper limit, in tokens
        #   system=system                the system prompt
        #   tools=tools                  the tools it may ask for
        #   messages=messages            the whole history, in every round
        response = client.messages.create(model=MODEL, max_tokens=16000, system=system, tools=tools, messages=messages)

        # We append the model's reply (response.content) to messages as an assistant turn, so the next request carries it.
        messages.append({"role": "assistant", "content": response.content})

        #   Good practice: Read stop_reason after every reply, and on "tool_use" run the requested tools in your own code: the model only asks, so that is where a check can still say no.

        #   Bad practice: Running every tool the model asks for at once, with no check in between: a wrong process_refund call is paid the moment the model asks for it.

        # Step 2:

        # We log the round number and response.stop_reason, the reason the model stopped this reply.
        log(f"[2] round {round_no}: stop_reason = {response.stop_reason}")

        # Only "tool_use" means the model is waiting for tool results; every other stop_reason goes on to Step 7.
        if response.stop_reason == "tool_use":
            # One reply can ask for several tools, so we collect their results in the list results and send them back together.
            results = []

            # We start an empty list for the reply's tool_use blocks.
            tool_blocks = []

            # We go through the blocks of the reply (response.content) one at a time, in their order.
            for reply_block in response.content:
                # If the block asks for a tool (its type is "tool_use"), we add it to tool_blocks; other blocks, such as text, are left out.
                if reply_block.type == "tool_use":
                    tool_blocks.append(reply_block)

            # We go through the tool_use blocks one at a time, in the order the model asked for them.
            for block in tool_blocks:
                # We log the tool the model asks for, with its input written as JSON by json.dumps().
                log(f"    Claude asks for {block.name}({json.dumps(block.input)})")

                # use_tool() runs the PreToolUse hooks, the tool, then the PostToolUse hooks; it gives back the result and whether a hook blocked the call.
                #   use_tool(...)          runs this one call
                #   hooks or {}            the table; {} when it is None
                #   result, blocked = ...  fills two names
                result, blocked = use_tool(block, call_tool, hooks or {})

                # We append the tool's name to run.calls, the list of every call the model asked for, in order.
                run.calls.append(block.name)

                #   Good practice: Answer every denied call with a tool_result, is_error true and a reason that names the call to make first, because the API needs a result for every tool_use.

                #   Bad practice: Dropping a denied call with no tool_result: the API refuses the next request; a bare "error" with no reason leaves the model guessing what to do next.

                # Step 5:

                # We append a tool_result for this call, for a denied call as well as for one that ran.
                #   "type": "tool_result"    says what the dict is
                #   "tool_use_id": block.id  the call it answers
                #   "content": ...           the tool's text, or the reason
                #   "is_error": ...          True: failed or denied
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": result["content"], "is_error": result["isError"]})

                # run.blocked keeps the names of the calls a hook stopped, so main() can show them at the end.
                if blocked:
                    # We append the stopped call's name to run.blocked.
                    run.blocked.append(block.name)

                    # We log that the tool did not run and that its reason goes back as a tool_result marked is_error.
                    log(f"[5] {block.name}: not run; the reason goes back as a tool_result, is_error")

            # One user turn answers every tool_use block from this response: we append it to messages.
            messages.append({"role": "user", "content": results})

            # continue starts the next round, so the loop asks the model again.
            continue

        #   Good practice: Count a run as finished only on stop_reason "end_turn", and check what really happened in your own system, not in the model's final words.

        #   Bad practice: Taking any reply without a tool call as the answer: a "max_tokens" stop is cut off, and "The refund is done" proves nothing until the backend shows it.

        # Step 7:

        # The run is finished only when stop_reason is "end_turn"; we keep that True or False in run.finished.
        run.finished = response.stop_reason == "end_turn"

        # If the turn finished, its text is the answer: we gather the reply's text blocks.
        if run.finished:
            # We start an empty list for the texts of the reply.
            texts = []

            # We go through the blocks of the reply (response.content) one at a time, in their order.
            for reply_block in response.content:
                # If the block is text (its type is "text"), we add its text to texts.
                if reply_block.type == "text":
                    texts.append(reply_block.text)

            # We glue the texts together with nothing between them ("".join) and keep that as run.answer.
            run.answer = "".join(texts)
        else:
            # If not, the reply stopped for another reason (max_tokens, refusal) and is no answer, so the answer says why the loop stopped.
            run.answer = f"[stopped early: {response.stop_reason}]"

        # We return the Run, with its answer, its calls and its blocked calls.
        return run

    # MAX_ROUNDS (10) is only a safety net: a conversation that never ends is stopped with this note.
    run.answer = "[stopped: round limit reached]"

    # We return the Run with that note as its answer.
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
