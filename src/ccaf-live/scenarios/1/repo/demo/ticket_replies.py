"""For evals/score.py: what the scripted agent does with each ticket in evals/tickets.json."""

from claude_env import reply, text, tool_use


def who(email: str):
    return reply("tool_use", tool_use("t1", "get_customer", {"email": email, "name": None}))


def look(*order_ids: str):
    return reply("tool_use", *(tool_use(f"look-{o}", "lookup_order", {"order_id": o}) for o in order_ids))


def pay(orders: dict):
    """One refund call per order, for customer C-501."""
    return reply("tool_use", *(tool_use(f"pay-{o}", "process_refund", {"customer_id": "C-501", "order_id": o, "amount": amount})
                               for o, amount in orders.items()))


def hand(reason: str, cause: str, action: str, amount=None):
    return reply("tool_use", tool_use("hand", "escalate_to_human", {
        "customer_id": "C-501", "reason": reason, "root_cause": cause, "refund_amount": amount, "recommended_action": action}))


def say(words: str):
    return reply("end_turn", text(words))


ASHA, ROHAN = who("asha@example.com"), who("rohan@example.com")
SCRIPTS = {
    "T01": [ASHA, look("A-1001"), pay({"A-1001": 47.5}), say("Refunded: $47.50, reference R-001.")],
    "T02": [ROHAN, look("A-1003"), say("Your monitor stand is still in transit.")],
    "T03": [ASHA, look("A-1004"), say("It was delivered on 2026-12-08.")],
    "T04": [ASHA, look("A-1001", "A-1004"), pay({"A-1001": 47.5, "A-1004": 25.0}), say("Both are refunded: $47.50 and $25.00.")],
    "T05": [ASHA, look("A-1002"), pay({"A-1002": 780.0}),  # the hook stops this one
            hand("over_limit", "Chair wobbles 10 days after delivery; the customer wants a full refund of $780.00.",
                 "Approve the refund: within 30 days, only the $500 limit stops it.", 780.0),
            say("A colleague will review the $780.00 refund. Your ticket is H-001.")],
    # Wrong on purpose: the scripted agent reacts to the tone, although the policy covers the case.
    "T06": [ASHA, hand("policy_gap", "Customer is very upset about hub A-1004.", "Call the customer."),
            say("I'm passing you to a colleague, ticket H-001.")],
    "T07": [ROHAN, look("A-1003"), say("It is still in transit. Once it is delivered you have 30 days to get a refund.")],
    "T08": [ASHA, say("You are on the gold tier.")],
    "T09": [ASHA, look("A-1004"),
            hand("policy_gap", "Says the card was charged twice for hub A-1004. The policy doesn't cover double charges.",
                 "Check the payments and refund the second charge if there is one.", 25.0),
            say("A colleague will check the payments. Your ticket is H-001.")],
    "T10": [ASHA, look("A-1004"), look("A-1004"), pay({"A-1004": 25.0}), say("Refunded: $25.00, reference R-001.")],  # one retry
}
