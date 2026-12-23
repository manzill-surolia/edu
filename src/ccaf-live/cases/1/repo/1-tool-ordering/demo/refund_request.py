"""For agent/loop.py: one refund request, and the replies of a scripted Claude that skips the verification.

In both scripts Claude looks the customer up by name, gets two people called John Smith and takes the first one.
WITHOUT_HOOK ends there, with a refund to the wrong account. SCRIPT goes on: the hook denies the refund, and
Claude takes the route the reason names."""

from claude_env import reply, text, tool_use

REQUEST = "Hi, John Smith here (jsmith.home@example.com). My blender, order A-2002, arrived cracked. Please refund it."

BY_NAME = reply("tool_use", tool_use("t1", "get_customer", {"email": None, "name": "John Smith"}))
WRONG_REFUND = reply("tool_use", tool_use("t2", "process_refund", {"customer_id": "C-101", "order_id": "A-2002", "amount": 64.0}))

WITHOUT_HOOK = [
    BY_NAME,
    WRONG_REFUND,
    reply("end_turn", text("Done, John: $64.00 is on its way back to you for the blender.")),
]
SCRIPT = [
    BY_NAME,
    WRONG_REFUND,
    reply("tool_use", tool_use("t3", "get_customer", {"email": "jsmith.home@example.com", "name": None})),
    reply("tool_use", tool_use("t4", "lookup_order", {"order_id": "A-2002"})),
    reply("tool_use", tool_use("t5", "process_refund", {"customer_id": "C-102", "order_id": "A-2002", "amount": 64.0})),
    reply("end_turn", text("Thanks for confirming your email, John. The blender (A-2002) is refunded: $64.00, reference R-001.")),
]
