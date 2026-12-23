"""E1.3: every failure says what kind it is, and only a timeout is worth the same call again."""

import unittest

from agent.prompts import SYSTEM
from backend import expenses
from mcp_server.errors import KINDS, MAX_TRIES, RetryCap, explain, read_result
from mcp_server.server import call_tool


class ErrorsTest(unittest.TestCase):
    def setUp(self):
        expenses.reset()

    def check_error(self, category: str, retryable: bool, name: str, **args):
        result = call_tool(name, args)
        self.assertTrue(result["isError"])
        error = read_result(result)
        self.assertEqual((error["errorCategory"], error["isRetryable"]), (category, retryable))
        self.assertTrue(error["description"])

    def test_each_failure_gets_its_category(self):
        expenses.OUTAGES["get_expense"] = 1
        self.check_error("transient", True, "get_expense", expense_id="EX-204")
        self.check_error("validation", False, "get_expense", expense_id="EX-240")
        self.check_error("validation", False, "get_expense", claim="EX-204")
        self.check_error("validation", False, "delete_expense", expense_id="EX-204")
        self.check_error("validation", False, "search_expenses", employee_id="EMP-12", month="November")
        self.check_error("permission", False, "get_expense", expense_id="EX-301")
        self.check_error("business", False, "approve_reimbursement", expense_id="EX-211", amount=64.0)

    def test_a_search_that_finds_nothing_is_a_success(self):
        result = call_tool("search_expenses", {"employee_id": "EMP-12", "month": "2026-09"})
        self.assertEqual((result["isError"], read_result(result)), (False, {"claims": []}))

    def test_a_service_that_is_down_is_transient(self):
        error = read_result(explain(ConnectionRefusedError("connect to 10.0.0.5 refused")))
        self.assertEqual((error["errorCategory"], error["isRetryable"]), ("transient", True))
        self.assertNotIn("10.0.0.5", error["description"])

    def test_an_unknown_failure_hides_its_internals(self):
        error = read_result(explain(RuntimeError("password=hunter2")))
        self.assertEqual((error["errorCategory"], error["isRetryable"]), ("unknown", False))
        self.assertNotIn("hunter2", error["description"])

    def test_after_three_timeouts_the_tool_is_left_alone(self):
        expenses.OUTAGES["get_expense"] = 5
        tool = RetryCap(call_tool)
        tries = [read_result(tool("get_expense", {"expense_id": "EX-204"}))["isRetryable"] for _ in range(6)]
        self.assertEqual(tries, [True, True] + [False] * 4)
        self.assertEqual(expenses.OUTAGES["get_expense"], 5 - MAX_TRIES)  # calls 4 to 6 never reached it

    def test_the_prompt_explains_every_category(self):
        for category, _ in KINDS.values():
            self.assertIn(f"- {category}: ", SYSTEM)


if __name__ == "__main__":
    unittest.main()
