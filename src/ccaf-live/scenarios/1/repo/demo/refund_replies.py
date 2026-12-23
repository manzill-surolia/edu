"""For hooks/refund_guard.py. This scripted agent skips verification at first, the way a prompt-only agent sometimes would."""

from claude_env import reply, text, tool_use

REQUEST = ("I'm customer C-501, asha@example.com. Lamp A-1001 ($47.50) is broken, chair A-1002 ($780) wobbles. "
           "Please refund both.")
SCRIPT = [
    reply("tool_use", tool_use("t1", "process_refund", {"customer_id": "C-501", "order_id": "A-1001", "amount": 47.5})),
    reply("tool_use", tool_use("t2", "get_customer", {"email": "asha@example.com", "name": None})),
    reply("tool_use", tool_use("t3", "process_refund", {"customer_id": "C-501", "order_id": "A-1001", "amount": 47.5}),
          tool_use("t4", "process_refund", {"customer_id": "C-501", "order_id": "A-1002", "amount": 780.0})),
    reply("tool_use", tool_use("t5", "escalate_to_human", {
        "customer_id": "C-501", "reason": "over_limit",
        "root_cause": "Chair A-1002 ($780.00) wobbles and the customer wants a full refund.",
        "refund_amount": 780.0, "recommended_action": "Approve or refuse the refund. Lamp A-1001 is already refunded."})),
    reply("end_turn", text("Your lamp is refunded ($47.50). The chair refund of $780.00 needs a colleague's approval: ticket H-001.")),
]
