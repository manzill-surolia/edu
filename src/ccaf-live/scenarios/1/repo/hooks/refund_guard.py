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

        # Step 1: Deny the call unless this conversation verified the order's owner.
        #   Why: a customer number in a message is no proof of who is writing.
        #   - Neither is a number Claude is sure about.
        #   - get_customer must have verified the owner in THIS conversation.
        #   - Here an email match verifies; a real shop also checks that the
        #     person controls the address (a login or a one-time code).
        order = store.ORDERS.get(args.get("order_id"))
        if not self.verified or (order and order["customer_id"] not in self.verified):
            self.log(f"[1] {name} {args.get('order_id')}: DENIED, customer not verified")
            return deny("The owner of this order is not verified in this conversation. Call get_customer with the "
                        "email the customer gave, then try again. Never act on another customer's order.")
        if name == "lookup_order":
            return {}

        # Step 3: Block a refund that takes the order over the limit.
        #   Why: above the limit a person decides, not the agent.
        #   - Earlier refunds count too, so two of $400 don't slip through.
        #   - The reason names the allowed route: escalate_to_human.
        #   - Claude makes the hand-over, so it can write the root cause for
        #     the note (evals/score.py counts a miss); to make it certain,
        #     open the ticket here in code.
        if store.refunded(args["order_id"]) + args["amount"] > REFUND_LIMIT:
            self.denied.append({"order_id": args["order_id"], "amount": args["amount"], "rule": f"over ${REFUND_LIMIT:.0f}"})
            self.log(f"[3] {name} {args['order_id']} ${args['amount']:.2f}: DENIED, over ${REFUND_LIMIT:.0f}")
            return deny(f"Refunds over ${REFUND_LIMIT:.0f} per order need a person. Do not split the amount. Call "
                        "escalate_to_human with the order and the amount, and tell the customer.")

        # Step 4: Let a call inside the rules go ahead: return {}.
        #   Why: inside the rules the hook has no opinion.
        self.log(f"[4] {name} {args['order_id']} ${args['amount']:.2f}: allowed")
        return {}

    def after_tool(self, event: dict) -> dict:
        # Step 2: Record who is verified from the tool's result, after it ran.
        #   Why: only one match by email counts; a name can fit several people.
        found = read_result(event["tool_response"])
        if short_name(event["tool_name"]) == "get_customer" and found.get("matched_by") == "email" and len(found["matches"]) == 1:
            self.verified.add(found["matches"][0]["customer_id"])
            self.log(f"[2] verified: {found['matches'][0]['customer_id']}")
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

    # Step 5: Print what the backend holds, not what the agent says it did.
    #   Why: only the backend shows what really happened.
    #   - A denied refund left no trace here.
    #   - The chair is waiting for a person.
    say(f"[5] refunds paid: {[(r['order_id'], r['amount']) for r in store.REFUNDS]}")
    say(f"[5] handed over:  {[(t['ticket_id'], t['reason']) for t in store.ESCALATIONS]}")
    print(f"answer: {answer}")


if __name__ == "__main__":
    main()
