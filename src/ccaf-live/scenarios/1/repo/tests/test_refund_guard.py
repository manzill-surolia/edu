"""S1.3: no refund without a verified customer, and none over $500."""

import unittest
from pathlib import Path

from agent.loop import PREFIX
from backend import store
from hooks.refund_guard import REFUND_LIMIT, RefundGuard
from mcp_server.server import TOOLS, call_tool


def refund(guard: RefundGuard, order_id: str, amount: float) -> str:
    event = {"tool_name": PREFIX + "process_refund", "tool_input": {"customer_id": "C-501", "order_id": order_id, "amount": amount}}
    return guard.before_tool(event).get("hookSpecificOutput", {}).get("permissionDecision", "no opinion")


def verify(guard: RefundGuard, **who) -> None:
    result = call_tool("get_customer", {"email": None, "name": None} | who)
    guard.after_tool({"tool_name": PREFIX + "get_customer", "tool_response": result["content"]})


class GuardTest(unittest.TestCase):
    def setUp(self):
        store.reset()
        self.guard = RefundGuard()

    def test_a_refund_before_verification_is_denied(self):
        self.assertEqual(refund(self.guard, "A-1001", 47.5), "deny")
        verify(self.guard, email="asha@example.com")
        self.assertEqual(refund(self.guard, "A-1001", 47.5), "no opinion")

    def test_a_name_is_not_enough(self):
        verify(self.guard, name="Asha Verma")
        self.assertEqual(refund(self.guard, "A-1001", 47.5), "deny")

    def test_over_the_limit_is_denied_also_in_two_parts(self):
        verify(self.guard, email="asha@example.com")
        self.assertEqual(refund(self.guard, "A-1002", 780.0), "deny")
        call_tool("process_refund", {"customer_id": "C-501", "order_id": "A-1002", "amount": 400.0})
        self.assertEqual(refund(self.guard, "A-1002", 380.0), "deny")

    def test_code_policy_and_tool_description_name_the_same_limit(self):
        policy = Path(__file__).resolve().parents[1] / "policies" / "refund_policy.md"
        description = next(t["description"] for t in TOOLS if t["name"] == "process_refund")
        for words in (policy.read_text(encoding="utf-8"), description):
            self.assertIn(f"${REFUND_LIMIT:.0f}", words)


if __name__ == "__main__":
    unittest.main()
