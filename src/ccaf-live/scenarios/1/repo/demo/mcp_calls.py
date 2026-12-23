"""For mcp_server/server.py: one call per kind of result, then an agent whose first order lookup times out."""

from claude_env import reply, text, tool_use

# (step it shows, what is down, tool, arguments)
CALLS = [
    (3, [], "lookup_order", {"order_id": "1001"}),
    (4, ["lookup_order"], "lookup_order", {"order_id": "A-1001"}),
    (4, [], "process_refund", {"customer_id": "C-501", "order_id": "A-1003", "amount": 62.0}),
    (4, [], "process_refund", {"customer_id": "C-501", "order_id": "A-1001", "amount": 90.0}),
    (5, [], "get_customer", {"email": "nobody@example.com", "name": None}),
]
REQUEST = "asha@example.com here. Has my hub, order A-1004, arrived?"
SCRIPT = [
    reply("tool_use", tool_use("t1", "get_customer", {"email": "asha@example.com", "name": None})),
    reply("tool_use", tool_use("t2", "lookup_order", {"order_id": "A-1004"})),
    reply("tool_use", tool_use("t3", "lookup_order", {"order_id": "A-1004"})),  # the same call again
    reply("end_turn", text("Your USB hub (A-1004) was delivered on 8 December.")),
]
