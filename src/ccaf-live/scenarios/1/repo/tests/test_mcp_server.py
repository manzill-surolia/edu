"""S1.2: every failure says what kind it is, and an empty search is not a failure."""

import unittest

from backend import store
from hooks.refund_guard import RefundGuard
from mcp_server.errors import read_result
from mcp_server.server import TOOLS, call_tool, guarded_call


class ServerTest(unittest.TestCase):
    def setUp(self):
        store.reset()

    def check_error(self, category: str, retryable: bool, name: str, **args):
        result = call_tool(name, args)
        self.assertTrue(result["isError"])
        self.assertEqual((read_result(result)["errorCategory"], read_result(result)["isRetryable"]), (category, retryable))

    def test_only_a_timeout_is_worth_the_same_call_again(self):
        store.OUTAGES.append("lookup_order")
        self.check_error("transient", True, "lookup_order", order_id="A-1001")
        self.check_error("validation", False, "lookup_order", order_id="1001")
        self.check_error("permission", False, "process_refund", customer_id="C-501", order_id="A-1003", amount=62.0)
        self.check_error("business", False, "process_refund", customer_id="C-501", order_id="A-1001", amount=90.0)

    def test_an_order_in_transit_is_not_refunded(self):
        self.check_error("business", False, "process_refund", customer_id="C-502", order_id="A-1003", amount=62.0)
        self.assertEqual(store.REFUNDS, [])

    def test_a_refund_after_30_days_is_refused(self):
        store.ORDERS["A-1001"]["delivered"] = "2026-11-01"  # 44 days before the demo's date
        self.check_error("business", False, "process_refund", customer_id="C-501", order_id="A-1001", amount=47.5)
        self.assertEqual(store.REFUNDS, [])

    def test_nobody_found_is_a_normal_result(self):
        result = call_tool("get_customer", {"email": "nobody@example.com", "name": None})
        self.assertFalse(result["isError"])
        self.assertEqual(read_result(result)["matches"], [])

    def test_an_mcp_client_cannot_get_past_the_guard(self):
        guard = RefundGuard()
        lamp, chair = ({"customer_id": "C-501", "order_id": o, "amount": a} for o, a in (("A-1001", 47.5), ("A-1002", 780.0)))
        self.assertTrue(guarded_call(guard, "process_refund", lamp)["isError"])  # not verified yet
        guarded_call(guard, "get_customer", {"email": "asha@example.com", "name": None})
        self.assertTrue(guarded_call(guard, "process_refund", chair)["isError"])  # over $500
        self.assertFalse(guarded_call(guard, "process_refund", lamp)["isError"])
        self.assertEqual([r["order_id"] for r in store.REFUNDS], ["A-1001"])

    def test_an_incomplete_call_is_explained_not_a_crash(self):
        guard = RefundGuard()
        guarded_call(guard, "get_customer", {"email": "asha@example.com", "name": None})
        result = guarded_call(guard, "process_refund", {"customer_id": "C-501", "order_id": "A-1001"})
        self.assertEqual(read_result(result)["errorCategory"], "validation")

    def test_claude_cannot_add_fields_to_a_hand_over(self):
        self.check_error("validation", False, "escalate_to_human", customer_id=None, reason="policy_gap", root_cause="x",
                         refund_amount=None, recommended_action="x", already_refunded=[])

    def test_schemas_are_strict(self):
        for t in TOOLS:
            self.assertTrue(t["strict"])
            self.assertEqual(set(t["input_schema"]["required"]), set(t["input_schema"]["properties"]))


if __name__ == "__main__":
    unittest.main()
