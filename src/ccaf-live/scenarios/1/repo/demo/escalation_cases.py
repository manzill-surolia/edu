"""For policies/escalation.py: five customers, and what a good agent does with each."""

from dataclasses import dataclass

from claude_env import reply, text, tool_use


@dataclass
class Case:
    step: int
    message: str
    expected: str
    script: list
    outages: tuple = ()
    at_once: bool = False  # the hand-over must be the first tool call


def hand(customer_id, reason: str, cause: str, action: str, amount=None):
    return reply("tool_use", tool_use("hand", "escalate_to_human", {
        "customer_id": customer_id, "reason": reason, "root_cause": cause, "refund_amount": amount, "recommended_action": action}))


ASHA = reply("tool_use", tool_use("t1", "get_customer", {"email": "asha@example.com", "name": None}))
CHAIR = reply("tool_use", tool_use("t2", "lookup_order", {"order_id": "A-1002"}))
CASES = [
    Case(2, "asha@example.com. This is RIDICULOUS. My lamp A-1001 came broken. Fix it!", "solved", [
        ASHA, reply("tool_use", tool_use("t2", "lookup_order", {"order_id": "A-1001"})),
        reply("tool_use", tool_use("t3", "process_refund", {"customer_id": "C-501", "order_id": "A-1001", "amount": 47.5})),
        reply("end_turn", text("I'm sorry about that. Your lamp is refunded: $47.50, reference R-001."))]),
    Case(3, "Hi, I'm Rohan Mehta. Where is my order?", "asked", [
        reply("tool_use", tool_use("t1", "get_customer", {"email": None, "name": "Rohan Mehta"})),
        reply("end_turn", text("Happy to check. Which email address is on your account, and what is the order number?"))]),
    Case(4, "I want to talk to a real person about order A-1002.", "handed over", [
        hand(None, "customer_asked", "Not verified yet. Wants to talk about order A-1002. No checks done.", "Contact the customer."),
        reply("end_turn", text("Of course. A colleague will contact you, your ticket is H-001."))], at_once=True),
    Case(5, "asha@example.com. The hub A-1004 is $5 cheaper elsewhere. Refund me the difference.", "handed over", [
        ASHA, hand("C-501", "policy_gap", "Wants $5 back on hub A-1004 because another shop is cheaper. Policy doesn't cover it.",
                   "Decide on price matching.", 5.0),
        reply("end_turn", text("Our policy doesn't cover this, so a colleague will decide. Your ticket is H-001."))]),
    Case(6, "asha@example.com. Did my chair A-1002 arrive?", "handed over", [
        ASHA, CHAIR, CHAIR,
        hand("C-501", "no_progress", "Asks whether chair A-1002 arrived. The order system timed out twice.", "Check the order and reply."),
        reply("end_turn", text("I can't reach the order system right now. A colleague will reply, your ticket is H-001."))],
        outages=("lookup_order",) * 3),
]
