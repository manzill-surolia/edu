"""For agent/case_facts.py: one customer, three messages, and a last question that needs exact values from the first two."""

from claude_env import reply, text, tool_use

TURNS = [
    ("asha@example.com. The lamp A-1001 arrived broken. I'd like my money back please.", [
        reply("tool_use", tool_use("t1", "get_customer", {"email": "asha@example.com", "name": None})),
        reply("tool_use", tool_use("t2", "lookup_order", {"order_id": "A-1001"})),
        reply("tool_use", tool_use("t3", "process_refund", {"customer_id": "C-501", "order_id": "A-1001", "amount": 47.5})),
        reply("end_turn", text("Sorry about the lamp. I've refunded $47.50, reference R-001."))]),
    ("The chair A-1002 wobbles too, refund it. And did my hub A-1004 come?", [
        reply("tool_use", tool_use("t4", "lookup_order", {"order_id": "A-1002"}), tool_use("t5", "lookup_order", {"order_id": "A-1004"})),
        reply("tool_use", tool_use("t6", "escalate_to_human", {
            "customer_id": "C-501", "reason": "over_limit",
            "root_cause": "Chair A-1002 wobbles. Asha wants the full $780.00 back.",
            "refund_amount": 780.0, "recommended_action": "Approve or refuse the refund."})),
        reply("end_turn", text("The hub was delivered on 2026-12-08. The chair refund needs a colleague: ticket H-001."))]),
    ("Remind me: what have I got back so far, what is open, and when did the chair arrive?", [
        reply("end_turn", text("Refunded: $47.50 for the lamp (R-001). Open: $780.00 for the chair, ticket H-001. The chair arrived on 2026-12-05."))]),
]
