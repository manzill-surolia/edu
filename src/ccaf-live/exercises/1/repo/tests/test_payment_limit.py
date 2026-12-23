"""E1.4: nothing over $500 is paid by the agent, and the claim goes to the manager."""

import asyncio
import importlib.util
import unittest

from agent.wiring import agent_tools
from backend import expenses
from escalation.workflow import escalate
from hooks.payment_limit import agent_sdk_options, guard, limit_hook
from mcp_server.errors import read_result
from mcp_server.server import call_tool


class PaymentLimitTest(unittest.TestCase):
    def setUp(self):
        expenses.reset()
        self.tools = agent_tools()  # what the agent really gets

    def pay(self, expense_id: str, amount: float) -> dict:
        return self.tools("approve_reimbursement", {"expense_id": expense_id, "amount": amount})

    def test_over_the_limit_is_blocked_whatever_amount_is_sent(self):
        for amount in (1240.0, 499.0):
            result = self.pay("EX-215", amount)
            self.assertTrue(result["isError"])
            # The hook's reason, not the tool's: the tool alone also refuses $499, as bad input.
            error = read_result(result)
            self.assertEqual(error["errorCategory"], "business")
            self.assertIn("need a manager", error["description"])
        self.assertEqual(expenses.PAYMENTS, [])
        self.assertEqual([t["expense_id"] for t in expenses.TICKETS], ["EX-215"])  # two tries, one ticket
        decision = limit_hook("approve_reimbursement", {"expense_id": "EX-215", "amount": 499.0})  # the hook alone
        self.assertEqual(decision["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_exactly_500_is_paid(self):
        self.assertFalse(self.pay("EX-220", 500.0)["isError"])
        self.assertEqual(expenses.TICKETS, [])

    def test_claude_gets_the_ticket_number_and_no_retry(self):
        error = read_result(self.pay("EX-215", 1240.0))
        self.assertIn("M-001", error["description"])
        self.assertFalse(error["isRetryable"])

    def test_the_block_holds_when_the_ticket_system_is_down(self):
        expenses.OUTAGES["escalate_to_manager"] = 1
        result = self.pay("EX-215", 1240.0)
        self.assertTrue(result["isError"])
        self.assertIn("could not be opened", read_result(result)["description"])
        self.assertEqual((expenses.PAYMENTS, expenses.TICKETS), ([], []))

    def test_input_of_the_wrong_type_gets_an_error_result(self):
        self.assertTrue(self.pay(["EX-215"], 1240.0)["isError"])
        self.assertEqual(expenses.PAYMENTS, [])

    def test_a_hook_that_crashes_pays_nothing(self):
        def broken(name, args, log):
            raise RuntimeError("bug in the hook")
        with self.assertRaises(RuntimeError):
            guard(call_tool, broken)("approve_reimbursement", {"expense_id": "EX-204", "amount": 84.5})
        self.assertEqual(expenses.PAYMENTS, [])

    def test_the_hook_leaves_other_tools_alone(self):
        self.assertEqual(limit_hook("get_expense", {"expense_id": "EX-215"}), {})

    def test_the_ticket_stands_on_its_own(self):
        ticket = escalate("EX-215", "The employee asks for a person.", "Call the employee.")
        self.assertEqual(ticket, {"ticket_id": "M-001", "employee_id": "EMP-12", "expense_id": "EX-215",
                                  "category": "conference pass", "amount": 1240.0, "receipt": True,
                                  "reason": "The employee asks for a person.", "recommended_action": "Call the employee."})
        with self.assertRaises(PermissionError):
            escalate("EX-301", "Not my claim.", "None.")

    def test_a_second_escalation_adds_to_the_ticket(self):
        self.pay("EX-215", 1240.0)
        ticket = escalate("EX-215", "The employee asks for a person.", "Call the employee.")
        self.assertEqual(ticket["ticket_id"], "M-001")
        self.assertEqual(ticket["reason"], "$1,240.00 is over the $500 limit. Also: The employee asks for a person.")
        self.assertEqual(ticket["recommended_action"], "Approve or refuse the payment. Also: Call the employee.")

    def test_asking_for_a_person_needs_no_claim(self):
        result = self.tools("escalate_to_manager", {"expense_id": None, "reason": "The employee asks for a person.",
                                                    "recommended_action": "Call the employee."})
        self.assertFalse(result["isError"])
        self.assertEqual([(t["employee_id"], t["expense_id"]) for t in expenses.TICKETS], [("EMP-12", None)])

    @unittest.skipUnless(importlib.util.find_spec("claude_agent_sdk"), "needs claude-agent-sdk")
    def test_the_same_rule_as_an_sdk_hook(self):
        hook = agent_sdk_options().hooks["PreToolUse"][0].hooks[0]
        out = asyncio.run(hook({"tool_name": "mcp__expenses__approve_reimbursement",
                                "tool_input": {"expense_id": "EX-215", "amount": 1240.0}}, None, None))
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")


if __name__ == "__main__":
    unittest.main()
