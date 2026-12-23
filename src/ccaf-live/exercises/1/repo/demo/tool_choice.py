"""For mcp_server/tools.py: four test messages, the tool each one should reach, and what scripted Claude picks."""

from claude_env import reply, tool_use

TESTS = [("What is the status of EX-204?", "get_expense"),
         ("What did EMP-12 claim in November 2026?", "search_expenses"),
         # Two less clear ones: a question about a status, but without an id, and an id, but no look-up.
         ("Is the taxi I took in November 2026 paid yet? I'm EMP-12.", "search_expenses"),
         ("I'd like a person to look at EX-204.", "escalate_to_manager")]
SCRIPT = [reply("tool_use", tool_use("t1", "get_expense", {"expense_id": "EX-204"})),
          reply("tool_use", tool_use("t2", "search_expenses", {"employee_id": "EMP-12", "month": "2026-11"})),
          reply("tool_use", tool_use("t3", "search_expenses", {"employee_id": "EMP-12", "month": "2026-11"})),
          reply("tool_use", tool_use("t4", "escalate_to_manager", {
              "expense_id": "EX-204", "reason": "The employee asks for a person.",
              "recommended_action": "Contact the employee about EX-204."}))]
