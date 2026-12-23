"""For mcp_server/errors.py: one request per kind of error, with the replies of a scripted Claude that reacts well."""

from claude_env import reply, text, tool_use

# kind: (flow step it shows, request, replies)
CASES = {
    # The first lookup times out (mcp_server/errors.py sets that up); the same call again works.
    "transient": (4, "What is the status of EX-204?", [
        reply("tool_use", tool_use("a1", "get_expense", {"expense_id": "EX-204"})),
        reply("tool_use", tool_use("a2", "get_expense", {"expense_id": "EX-204"})),
        reply("end_turn", text("EX-204, your $84.50 train ticket, is submitted and not paid yet."))]),

    # There is no EX-240: the employee mixed up two digits.
    "validation": (5, "What is the status of my November 2026 train claim, EX-240?", [
        reply("tool_use", tool_use("b1", "get_expense", {"expense_id": "EX-240"})),
        reply("tool_use", tool_use("b2", "search_expenses", {"employee_id": "EMP-12", "month": "2026-11"})),
        reply("tool_use", tool_use("b3", "get_expense", {"expense_id": "EX-204"})),
        reply("end_turn", text("There is no EX-240. Your November train claim is EX-204: $84.50, submitted."))]),

    # EX-301 belongs to EMP-31.
    "permission": (6, "How much is my colleague's claim EX-301?", [
        reply("tool_use", tool_use("c1", "get_expense", {"expense_id": "EX-301"})),
        reply("end_turn", text("I can't show EX-301: you can only see your own claims. Please ask your colleague directly."))]),

    # The taxi claim has no receipt.
    "business": (7, "Please pay back my taxi, EX-211, $64.", [
        reply("tool_use", tool_use("d0", "get_expense", {"expense_id": "EX-211"})),
        reply("tool_use", tool_use("d1", "approve_reimbursement", {"expense_id": "EX-211", "amount": 64.0})),
        reply("end_turn", text("I can't pay EX-211 yet: claims over $25 need a receipt. Add one and ask me again."))]),
}
