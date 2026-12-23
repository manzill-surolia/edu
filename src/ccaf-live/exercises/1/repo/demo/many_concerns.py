"""For agent/concerns.py: four concerns in one message. The first draft forgets one of them on purpose."""

import json

from claude_env import reply, text, tool_use

REQUEST = ("Hi, a few things. Please pay back EX-204. I also need EX-215 paid, that's the conference pass. "
           "Why hasn't EX-211 been paid? And how much did I claim in total in November 2026?")
SCRIPT = [
    reply("end_turn", text(json.dumps({"concerns": [
        {"request": "Pay back EX-204", "expense_id": "EX-204"},
        {"request": "Pay back the conference pass", "expense_id": "EX-215"},
        {"request": "Explain why EX-211 is unpaid", "expense_id": "EX-211"},
        {"request": "Total claimed in November 2026", "expense_id": None}]}))),
    reply("tool_use", tool_use("t1", "get_expense", {"expense_id": "EX-204"}),
          tool_use("t2", "get_expense", {"expense_id": "EX-215"}),
          tool_use("t3", "get_expense", {"expense_id": "EX-211"}),
          tool_use("t4", "search_expenses", {"employee_id": "EMP-12", "month": "2026-11"})),
    reply("tool_use", tool_use("t5", "approve_reimbursement", {"expense_id": "EX-204", "amount": 84.5}),
          tool_use("t6", "approve_reimbursement", {"expense_id": "EX-215", "amount": 1240.0})),
    # This draft leaves out EX-211, so the check in agent/concerns.py has something to catch.
    reply("end_turn", text("EX-204 is paid ($84.50). EX-215 is with your manager, ticket M-001. "
                           "You claimed $1,388.50 in November.")),
    reply("end_turn", text("EX-204 is paid: $84.50. EX-215 ($1,240.00) needs a manager because it is over $500, so I opened "
                           "ticket M-001. EX-211 is unpaid because it has no receipt: add one and I can pay it. "
                           "In November 2026 you claimed $1,388.50 in total.")),
]
