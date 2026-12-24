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

    def before_tool(self, event: dict) -> dict:
        name, args = short_name(event["tool_name"]), event["tool_input"]
        if name not in ("lookup_order", "process_refund"):
            return {}  # no opinion: the call goes ahead

        # Step 1: Block process_refund until get_customer has returned a verified customer ID for the order's owner.
        #
        #   Asha's message says "I'm customer C-501", but a number typed in a message proves nothing, and neither does Claude being sure of it: anyone could ask to refund her lamp A-1001 that way.
        #
        #   Good practice: enforce a rule that must always hold, such as verifying the customer before a refund, in a PreToolUse hook: a rule in the prompt only makes Claude likely to obey.
        #   Bad practice: trusting a customer number typed in the chat, or Claude saying it checked: anyone can type someone else's number and get their refund.
        #
        #   The fix is a check in code before every order look-up and refund, which denies the call until this conversation has verified the owner: before_tool(event) runs it.
        # store.ORDERS gives the order's owner, so a customer verified here still can't reach someone else's order.
        order = store.ORDERS.get(args.get("order_id"))
        # self.verified is filled only by after_tool(event); while it is empty, or lacks the owner, the call is denied.
        if not self.verified or (order and order["customer_id"] not in self.verified):
            self.log(f"[1] {name} {args.get('order_id')}: DENIED, customer not verified")
            # deny(reason) is the Agent SDK's "don't run this tool": the tool never runs, and Claude gets the reason as its error.
            return deny("The owner of this order is not verified in this conversation. Call get_customer with the "
                        "email the customer gave, then try again. Never act on another customer's order.")
        # A verified look-up goes ahead; only a refund still has the limit to pass.
        if name == "lookup_order":
            return {}

        # Step 3: Block refunds exceeding $500 per order and redirect to alternative workflows: escalate_to_human.
        #
        #   Asha's chair A-1002 cost $780: above $500 a person decides, not the agent, and earlier refunds of the same order count too, so two refunds of $400 can't slip through one at a time.
        #
        #   Good practice: when a hook denies a call, say in the reason what Claude should do instead, such as hand the case to a person, because Claude reads the reason.
        #   Bad practice: a denial that says only "Blocked": Claude doesn't know the allowed route, so it may retry, split the amount into smaller refunds or give up.
        #
        #   The fix is to add this amount to what the order already got back and compare it with REFUND_LIMIT, with a reason that names the allowed route: before_tool(event) runs it.
        # store.refunded(order_id) adds up what this order already got back, so the limit is per order, not per call.
        if store.refunded(args["order_id"]) + args["amount"] > REFUND_LIMIT:
            # self.denied keeps each blocked refund with the rule it broke.
            self.denied.append({"order_id": args["order_id"], "amount": args["amount"], "rule": f"over ${REFUND_LIMIT:.0f}"})
            self.log(f"[3] {name} {args['order_id']} ${args['amount']:.2f}: DENIED, over ${REFUND_LIMIT:.0f}")
            # The reason says not to split the amount and to call escalate_to_human; the hook doesn't hand over itself, so evals/score.py counts a hand-over Claude misses.
            return deny(f"Refunds over ${REFUND_LIMIT:.0f} per order need a person. Do not split the amount. Call "
                        "escalate_to_human with the order and the amount, and tell the customer.")

        # Step 4: Let process_refund go ahead when it is inside the business rules: return {}.
        #
        #   The $47.50 refund of the lamp A-1001, once Asha is verified, breaks no rule, so the hook has nothing to say and must not get in the way.
        #
        #   Good practice: let a guard hook stay silent on calls that break no rule, so Claude's ordinary work goes ahead and only the risky calls are stopped.
        #   Bad practice: a guard that denies too broadly: Claude can't finish simple cases and hands over work it could have done itself.
        #
        #   The fix is to return an empty dict, which the Agent SDK reads as no decision, so the tool runs: the last lines of before_tool(event).
        # self.log(line) prints the allowed call, with its order and amount.
        self.log(f"[4] {name} {args['order_id']} ${args['amount']:.2f}: allowed")
        return {}

    def after_tool(self, event: dict) -> dict:
        # Step 2: Intercept tool results after get_customer runs, and record who is verified from them.
        #
        #   Claude could say "Asha is verified" without any check; only get_customer's own result counts, and only one match by email, because a name like Rohan Mehta fits two customers.
        #
        #   Good practice: record facts such as "customer verified" from the tool's own result in a PostToolUse hook, not from what Claude writes: Claude can state things it never checked.
        #   Bad practice: accepting Claude's "the customer is verified", or a match by name alone: two customers can share a name, and the wrong one gets verified.
        #
        #   The fix is a PostToolUse hook, code that runs after each tool call, that reads the result and adds that customer_id to self.verified: after_tool(event).
        # read_result(event["tool_response"]) opens the JSON that get_customer returned, not anything Claude wrote.
        found = read_result(event["tool_response"])
        # One match by email verifies here; a real shop also checks that the person controls the address (a login or a one-time code).
        if short_name(event["tool_name"]) == "get_customer" and found.get("matched_by") == "email" and len(found["matches"]) == 1:
            self.verified.add(found["matches"][0]["customer_id"])
            self.log(f"[2] verified: {found['matches'][0]['customer_id']}")
        # {} leaves the result as it is: this hook only records, it doesn't change what Claude reads.
        return {}


def main() -> None:
    from agent.loop import run_agent
    from agent.prompts import SYSTEM
    from claude_env import LIVE, get_client
    from demo import refund_replies
    from explain import explained
    from mcp_server.server import TOOLS, call_tool

    say = explained({
        1: "The hook runs before the tool and stops the call: a customer number in a message proves nothing.",
        2: "get_customer found one match by email. The hook records it from the tool's result, not from what Claude says.",
        3: "Over the limit a person decides. The reason tells Claude the allowed route: escalate_to_human.",
        4: "A verified customer and an amount inside the limit: the hook has no objection, so the tool runs.",
        5: "Check the backend, not the agent's words: what was really paid, and what waits for a person?",
    })
    store.reset()
    guard = RefundGuard(log=say)
    print(f"customer: {refund_replies.REQUEST}")
    if LIVE:
        from agent.sdk_agent import ask
        answer = ask(refund_replies.REQUEST, before_tool=guard.before_tool, after_tool=guard.after_tool)
    else:
        answer = run_agent(get_client(refund_replies.SCRIPT), refund_replies.REQUEST, system=SYSTEM, tools=TOOLS,
                           call_tool=call_tool, before_tool=guard.before_tool, after_tool=guard.after_tool).answer

    # Step 5: Show the deterministic guarantees in the backend, not in what the agent says it did.
    #
    #   A rule in the prompt only makes Claude likely to obey; the same rule in the hook's code holds every time, and that is what deterministic means. Whatever Claude's answer says, the backend shows it: only the lamp's $47.50 is paid, the denied chair left no refund, and its case waits for a person.
    #
    #   Good practice: after a run, check what really happened in the backend (payments made, tickets opened), not the agent's final message, which can claim actions that were denied.
    #   Bad practice: judging the run by Claude's answer: "your refund is done" can sit next to a refund the hook denied, and nobody notices the money never went.
    #
    #   The fix is to print store.REFUNDS and store.ESCALATIONS after the conversation, at the end of main().
    # store.REFUNDS holds only refunds that really ran: a denied call never reached the backend.
    say(f"[5] refunds paid: {[(r['order_id'], r['amount']) for r in store.REFUNDS]}")
    # store.ESCALATIONS holds each hand-over's ticket_id and reason.
    say(f"[5] handed over:  {[(t['ticket_id'], t['reason']) for t in store.ESCALATIONS]}")
    # The agent's own answer comes last, to compare with what the backend holds.
    print(f"answer: {answer}")


if __name__ == "__main__":
    main()
