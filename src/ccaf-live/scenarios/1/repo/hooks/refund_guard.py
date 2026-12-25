"""
A hook that stops a refund the rules don't allow.

before_tool (PreToolUse) checks an order call before it runs.
  - It denies the call unless the order's owner is verified.
  - It denies a refund over $500 per order: a person decides.
after_tool (PostToolUse) records who get_customer verified.

Run:
  python -m hooks.refund_guard          scripted replies, no key needed
  python -m hooks.refund_guard --live   real Claude, in the Agent SDK
"""

from __future__ import annotations

from agent.loop import short_name
from backend import store
from mcp_server.errors import read_result

REFUND_LIMIT = 500.00  # dollars per order without a person; policies/refund_policy.md says the same in words


def deny(reason: str) -> dict:
    """The Agent SDK's answer format for "don't run this tool". Claude receives the reason as the tool's error."""
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


class RefundGuard:
    """The rules for one conversation. `verified` is filled from tool results, never from what Claude says."""

    def __init__(self, log=lambda line: None):
        self.verified: set[str] = set()
        self.denied: list[dict] = []
        self.log = log

    # before_tool(): a PreToolUse hook that denies an order call the rules don't allow.
    #   def before_tool(...)  makes a method with this name; use_tool() in
    #                         agent/loop.py calls it before each tool, and
    #                         the Agent SDK does with --live
    #   self                  the RefundGuard of this conversation
    #   event: dict           input: the call, {"tool_name":
    #                         "mcp__support__process_refund", "tool_input":
    #                         {"order_id": "A-1001", "amount": 47.5}}
    #   -> dict               returns deny(reason), or {} to let it run
    def before_tool(self, event: dict) -> dict:
        # short_name() strips the mcp__support__ prefix off the tool's name: "process_refund".
        name = short_name(event["tool_name"])

        # args is the call's input: {"order_id": "A-1001", "amount": 47.5}.
        args = event["tool_input"]

        # If the tool is neither lookup_order nor process_refund, the hook has no opinion: {} lets the call go ahead.
        if name not in ("lookup_order", "process_refund"):
            return {}

        #   Good practice: enforce a rule that must always hold, such as verifying the customer before a refund, in a PreToolUse hook: a rule in the prompt only makes the model likely to obey.

        #   Bad practice: trusting a customer number typed in the chat, or the model saying it checked: anyone can type someone else's number and get their refund.

        # Step 1:

        # store.ORDERS.get() finds the order by the order_id in the call, or gives None when there is no such order.
        order = store.ORDERS.get(args.get("order_id"))

        # self.verified is filled only by after_tool(event), never from the chat; while it is empty, or lacks the order's owner, the call is denied.
        #   not self.verified     True while nobody is verified yet
        #   order and ...         only checked when the order exists
        #   order["customer_id"]  the order's owner: "C-501"
        #   not in self.verified  True when that owner isn't verified
        if not self.verified or (order and order["customer_id"] not in self.verified):
            # We log the [1] line: the call is denied, because the customer is not verified.
            self.log(f"[1] {name} {args.get('order_id')}: DENIED, customer not verified")

            # We return deny(reason), the Agent SDK's "don't run this tool": the tool never runs, and the model gets the reason as its error.
            return deny("The owner of this order is not verified in this conversation. Call get_customer with the "
                        "email the customer gave, then try again. Never act on another customer's order.")

        # A verified look-up goes ahead; only a refund still has the limit to pass.
        if name == "lookup_order":
            return {}

        #   Good practice: when a hook denies a call, say in the reason what the model should do instead, such as hand the case to a person, because the model reads the reason.

        #   Bad practice: a denial that says only "Blocked": the model doesn't know the allowed route, so it may retry, split the amount into smaller refunds or give up.

        # Step 3:

        # If what this order already got back, store.refunded(), plus the new amount is over REFUND_LIMIT, $500, the refund is denied: counting what was paid stops a split into smaller refunds.
        #   store.refunded(args["order_id"])  dollars paid back so far: 0.0
        #   + args["amount"]                  plus this refund: 780.0
        #   > REFUND_LIMIT                    True when over 500.0
        if store.refunded(args["order_id"]) + args["amount"] > REFUND_LIMIT:
            # self.denied keeps each blocked refund with the rule it broke.
            self.denied.append({"order_id": args["order_id"], "amount": args["amount"], "rule": f"over ${REFUND_LIMIT:.0f}"})

            # We log the [3] line: the refund is denied, over the limit (`:.0f` writes 500.0 as 500).
            self.log(f"[3] {name} {args['order_id']} ${args['amount']:.2f}: DENIED, over ${REFUND_LIMIT:.0f}")

            # We return deny() with a reason that says not to split the amount and to call escalate_to_human; the hook doesn't hand over itself, so evals/score.py counts a hand-over the model misses.
            return deny(f"Refunds over ${REFUND_LIMIT:.0f} per order need a person. Do not split the amount. Call "
                        "escalate_to_human with the order and the amount, and tell the customer.")

        #   Good practice: let a guard hook stay silent on calls that break no rule, so the model's ordinary work goes ahead and only the risky calls are stopped.

        #   Bad practice: a guard that denies too broadly: the model can't finish simple cases and hands over work it could have done itself.

        # Step 4:

        # We log the [4] line: the refund is allowed.
        self.log(f"[4] {name} {args['order_id']} ${args['amount']:.2f}: allowed")

        # We return {}: no objection, so the tool runs.
        return {}

    #   Good practice: record facts such as "customer verified" from the tool's own result in a PostToolUse hook, not from what the model writes: the model can state things it never checked.

    #   Bad practice: accepting the model's "the customer is verified", or a match by name alone: two customers can share a name, and the wrong one gets verified.

    # after_tool(): a PostToolUse hook that records which customer get_customer verified.
    #   def after_tool(...)  makes a method with this name; use_tool() in
    #                        agent/loop.py calls it after a tool that
    #                        worked, and the Agent SDK does with --live
    #   self                 the RefundGuard of this conversation
    #   event: dict          input: the call and its result, with
    #                        "tool_name": "mcp__support__get_customer"
    #   -> dict              returns {}: the result stays as it is
    def after_tool(self, event: dict) -> dict:
        # Step 2:

        # read_result() opens the JSON inside the tool's response: {"matches": [...], "matched_by": "email"}.
        found = read_result(event["tool_response"])

        # Only one match by email verifies: two customers can share a name. A real shop also checks that the person controls the address (a login or a one-time code).
        #   short_name(...) == "get_customer"   the call was get_customer
        #   found.get("matched_by") == "email"  it searched by email
        #   len(found["matches"]) == 1          and found exactly one
        if short_name(event["tool_name"]) == "get_customer" and found.get("matched_by") == "email" and len(found["matches"]) == 1:
            # We add the customer's id to self.verified, the set before_tool() checks.
            #   found["matches"][0]  the one match
            #   ["customer_id"]      its id: "C-501"
            self.verified.add(found["matches"][0]["customer_id"])

            # We log the [2] line with the verified customer's id: "verified: C-501".
            self.log(f"[2] verified: {found['matches'][0]['customer_id']}")

        # We return {}, which leaves the result as it is: this hook only records, it doesn't change what the model reads.
        return {}


# main(): runs one case through the guard, with scripted replies, or the real model in the Agent SDK with --live, then shows what the backend really did.
#   def main()  makes a function with this name; python -m
#               hooks.refund_guard runs it
#   -> None     returns nothing: it prints
def main() -> None:
    # We import run_agent(), the agent loop that calls the model and runs the tools it asks for.
    from agent.loop import run_agent

    # SYSTEM is the support agent's system prompt.
    from agent.prompts import SYSTEM

    # LIVE is True when the run was started with --live; get_client() gives the scripted client, or the real one with --live.
    from claude_env import LIVE, get_client

    # refund_replies holds this run's customer message (REQUEST) and its scripted replies (SCRIPT).
    from demo import refund_replies

    # We import explained(), which makes a print() that puts a step's note above that step's first line.
    from explain import explained

    # TOOLS are the four tool definitions, and call_tool() runs one call against the backend.
    from mcp_server.server import TOOLS, call_tool

    # say prints like print(), and above the first line that starts with [n] it prints note n of this dict.
    say = explained({
        1: "The hook runs before the tool and stops the call: a customer number in a message proves nothing.",
        2: "get_customer found one match by email. The hook records it from the tool's result, not from what Claude says.",
        3: "Over the limit a person decides. The reason tells Claude the allowed route: escalate_to_human.",
        4: "A verified customer and an amount inside the limit: the hook has no objection, so the tool runs.",
        5: "Check the backend, not the agent's words: what was really paid, and what waits for a person?",
    })

    # store.reset() puts the backend back to its starting data.
    store.reset()

    # We make a new RefundGuard for this run; its log is say.
    guard = RefundGuard(log=say)

    # We print the customer's message.
    print(f"customer: {refund_replies.REQUEST}")

    # With --live (LIVE), the real model works in the Agent SDK; otherwise run_agent() plays the scripted replies. Both use the guard's two hooks.
    if LIVE:
        # We import ask() only for a live run.
        from agent.sdk_agent import ask

        # ask() sends the message to the agent, with before_tool and after_tool as its hooks, and returns its answer.
        answer = ask(refund_replies.REQUEST, before_tool=guard.before_tool, after_tool=guard.after_tool)
    else:
        # run_agent() runs the loop with the scripted client and the guard's two hooks, and .answer keeps only the answer of the Run it returns.
        #   get_client(refund_replies.SCRIPT)  the scripted client
        #   refund_replies.REQUEST             the customer's message
        #   system=SYSTEM                      the support agent's prompt
        #   tools=TOOLS, call_tool=call_tool   the tools, and what runs them
        #   before_tool=..., after_tool=...    the guard's two hooks
        #   .answer                            the Run's answer, as text
        answer = run_agent(get_client(refund_replies.SCRIPT), refund_replies.REQUEST, system=SYSTEM, tools=TOOLS,
                           call_tool=call_tool, before_tool=guard.before_tool, after_tool=guard.after_tool).answer

    #   Good practice: after a run, check what really happened in the backend (payments made, tickets opened), not the agent's final message, which can claim actions that were denied.

    #   Bad practice: judging the run by the model's answer: "your refund is done" can sit next to a refund the hook denied, and nobody notices the money never went.

    # Step 5:

    # paid lists each refund store.REFUNDS really paid, as (order id, amount): [("A-1001", 47.5)] (the brackets are a short for loop).
    paid = [(r['order_id'], r['amount']) for r in store.REFUNDS]

    # We print the [5] line with paid.
    say(f"[5] refunds paid: {paid}")

    # handed lists each hand-over in store.ESCALATIONS, as (ticket_id, reason): [("H-001", "over_limit")].
    handed = [(t['ticket_id'], t['reason']) for t in store.ESCALATIONS]

    # We print the second [5] line with handed.
    say(f"[5] handed over:  {handed}")

    # We print the agent's own answer last, to compare with what the backend holds.
    print(f"answer: {answer}")


if __name__ == "__main__":
    main()
