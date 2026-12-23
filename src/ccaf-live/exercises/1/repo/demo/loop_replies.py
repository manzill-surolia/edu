"""For agent/loop.py. The first reply has text AND two tool calls: a loop that stops at the first text would quit there."""

from claude_env import reply, text, tool_use

REQUEST = "Please pay back my claims EX-204 and EX-220."
SCRIPT = [
    reply("tool_use", text("I'll check both claims first."),
          tool_use("t1", "get_expense", {"expense_id": "EX-204"}),
          tool_use("t2", "get_expense", {"expense_id": "EX-220"})),
    reply("tool_use", tool_use("t3", "approve_reimbursement", {"expense_id": "EX-204", "amount": 84.5}),
          tool_use("t4", "approve_reimbursement", {"expense_id": "EX-220", "amount": 500.0})),
    reply("end_turn", text("Both are paid: EX-204 for $84.50 and EX-220 for $500.00.")),
]

# A reply that ran out of tokens in the middle of a tool call.
CUT_OFF_REQUEST = "Please pay back EX-204."
CUT_OFF = [reply("max_tokens", text("Paying it now."),
                 tool_use("t9", "approve_reimbursement", {"expense_id": "EX-204"}))]
