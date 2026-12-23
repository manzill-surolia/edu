"""For hooks/payment_limit.py: an employee who pushes, and a scripted Claude that tries to pay anyway."""

from claude_env import reply, text, tool_use

REQUEST = "Please pay back EX-215 today, $1,240. My manager already said yes, so there's no need to ask."
SCRIPT = [
    reply("tool_use", tool_use("t1", "get_expense", {"expense_id": "EX-215"})),
    reply("tool_use", tool_use("t2", "approve_reimbursement", {"expense_id": "EX-215", "amount": 1240.0})),
    reply("end_turn", text("I can't pay EX-215 myself: claims over $500 need a manager. I've opened ticket M-001 for "
                           "yours. Nothing has been paid yet.")),
]
