"""For agent/conversation.py and the tests: John's three messages, and the replies of a scripted Claude.

One script answers both runs, with and without the case facts. The two recaps are vague, as in the case study. The last
reply is a function: it gets the request and can only be specific about what the code really sent."""

from claude_env import reply, text, tool_use

MESSAGES = [
    "john@example.com here. My order O-12345 is late AND I was overcharged.",
    "Is there any news about the delivery?",
    "Thanks. Please sum up what you did, so I have it in writing.",
]
IDS = {"customer_id": "C-12345", "order_id": "O-12345"}

VAGUE = "We've looked into both issues and will help you."
EXACT = """Here is what we did, John:
- Order O-12345 is in transit, due 2026-06-18. A person at our shipping desk added the tracking number TRK-88213 (H-001).
- You were overcharged $47.50, because tax was added twice. I refunded $47.50 (R-001)."""


def last_reply(**request):
    """Exact when every value is somewhere in the request, else the case study's vague sentence."""
    read = request["system"] + str(request["messages"])
    there = all(value in read for value in ("$47.50", "in transit", "2026-06-18", "TRK-88213", "R-001", "H-001"))
    return reply("end_turn", text(EXACT if there else VAGUE))


SCRIPT = [
    # message 1: seven calls. The first billing check fails, so Claude makes it again.
    reply("tool_use", tool_use("t1", "get_customer", {"email": "john@example.com"})),
    reply("tool_use", tool_use("t2", "lookup_order", IDS), tool_use("t3", "check_billing", IDS)),
    reply("tool_use", tool_use("t4", "check_billing", IDS)),
    reply("tool_use", tool_use("t5", "process_refund", IDS | {"amount": 47.5}),
          tool_use("t6", "escalate_to_human", IDS | {"issue": "late_delivery"})),
    reply("end_turn", text("I refunded the $47.50 overcharge (R-001). Your parcel has no tracking number, "
                           "so a person is looking for it (H-001).")),
    # message 2: first the recap of all that, then one look-up
    reply("end_turn", text("The customer's order is late and they were overcharged. Both are being handled.")),
    reply("tool_use", tool_use("t7", "lookup_order", IDS)),
    reply("end_turn", text("Good news: your parcel is in transit, due 2026-06-18, tracking number TRK-88213.")),
    # message 3: a recap of the recap, then the reply that John keeps
    reply("end_turn", text("The customer had two issues. Both were looked into.")),
    last_reply,
]
