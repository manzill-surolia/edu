"""
S1.3 · A hook that stops a refund the rules don't allow
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - A rule that must hold every time (verify before a refund, a $500
    limit) belongs in code. A prompt makes Claude likely to follow it,
    not certain.
  - PreToolUse runs before the tool and can deny the call. PostToolUse
    runs after it: too late to block, but the place to record, trim or
    normalize a result before Claude reads it.
  - A denial says why and what to do instead, so the agent moves on to
    the allowed route.

KEY IDEAS
  - The more a mistake costs, the stronger the guard: money and identity
    need a hook, tone needs a prompt.
  - Distractor: "make the prompt stricter: ALWAYS verify first!". Wrong:
    it lowers the rate of skipped checks, it doesn't close the hole.
  - Distractor: "add few-shot examples of the right order of tools".
    Wrong for the same reason: still a likelihood.
  - Distractor: "check the limit in PostToolUse". Wrong: the money is
    already paid when it runs.

RUN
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

        # Step 1: The order must belong to a customer get_customer has verified in THIS conversation. A
        # customer number in the message, or one Claude is sure about, is not proof of who is writing. In this
        # demo an email match counts as verified; a real shop would also check that the person controls that
        # address, for example with a login or a one-time code.
        order = store.ORDERS.get(args.get("order_id"))
        if not self.verified or (order and order["customer_id"] not in self.verified):
            self.log(f"[1] {name} {args.get('order_id')}: DENIED, customer not verified")
            return deny("The owner of this order is not verified in this conversation. Call get_customer with the "
                        "email the customer gave, then try again. Never act on another customer's order.")
        if name == "lookup_order":
            return {}

        # Step 3: Above the limit a person decides. Earlier refunds of the order count too, so two refunds
        # of $400 don't slip through. The amount checked is the one process_refund pays, so the number in the
        # call is the right one here. The block is certain; the hand-over is left to Claude, so that it can write
        # the root cause for the note, and evals/score.py counts a missed one. To make the hand-over certain
        # too, open the ticket here in code. The reason names the allowed route: escalate_to_human.
        if store.refunded(args["order_id"]) + args["amount"] > REFUND_LIMIT:
            self.denied.append({"order_id": args["order_id"], "amount": args["amount"], "rule": f"over ${REFUND_LIMIT:.0f}"})
            self.log(f"[3] {name} {args['order_id']} ${args['amount']:.2f}: DENIED, over ${REFUND_LIMIT:.0f}")
            return deny(f"Refunds over ${REFUND_LIMIT:.0f} per order need a person. Do not split the amount. Call "
                        "escalate_to_human with the order and the amount, and tell the customer.")

        # Step 4: Inside the rules the hook has no opinion, and {} lets the call go ahead as usual.
        self.log(f"[4] {name} {args['order_id']} ${args['amount']:.2f}: allowed")
        return {}

    def after_tool(self, event: dict) -> dict:
        # Step 2: Record who is verified from the tool's result, after it ran. Only one match by email
        # counts; a name can belong to several people.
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

    # Step 5: Look at what the backend holds, not at what the agent says it did. A denied refund left no
    # trace here, and the chair is waiting for a person.
    say(f"[5] refunds paid: {[(r['order_id'], r['amount']) for r in store.REFUNDS]}")
    say(f"[5] handed over:  {[(t['ticket_id'], t['reason']) for t in store.ESCALATIONS]}")
    print(f"answer: {answer}")


if __name__ == "__main__":
    main()
