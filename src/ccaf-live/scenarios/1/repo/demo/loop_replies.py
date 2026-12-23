"""For agent/loop.py. The second reply has text AND two tool calls: a loop that stops at the first text would quit there."""

from claude_env import reply, text, tool_use

REQUEST = "I'm asha@example.com. My lamp A-1001 arrived broken, please refund it. And did A-1004 arrive?"
SCRIPT = [
    reply("tool_use", tool_use("t1", "get_customer", {"email": "asha@example.com", "name": None})),
    reply("tool_use", text("Thanks Asha, checking both orders."),
          tool_use("t2", "lookup_order", {"order_id": "A-1001"}),
          tool_use("t3", "lookup_order", {"order_id": "A-1004"})),
    reply("tool_use", tool_use("t4", "process_refund", {"customer_id": "C-501", "order_id": "A-1001", "amount": 47.5})),
    reply("end_turn", text("Your lamp (A-1001) is refunded: $47.50, reference R-001. The USB hub (A-1004) was delivered on 8 December.")),
]
