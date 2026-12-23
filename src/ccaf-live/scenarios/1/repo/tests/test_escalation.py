"""S1.4: the criteria reach the prompt, and "stuck" is counted in code."""

import unittest

from agent.prompts import SYSTEM
from backend import store
from mcp_server.server import call_tool
from policies.escalation import HAND_OVER, StuckCheck


class EscalationTest(unittest.TestCase):
    def test_every_trigger_is_in_the_system_prompt(self):
        for rule in HAND_OVER:
            self.assertIn(rule, SYSTEM)
        self.assertIn("Anger is not a reason", SYSTEM)
        self.assertIn("If they still want a person, escalate at once.", SYSTEM)  # the case in between

    def test_the_second_failure_says_stop_retrying(self):
        store.reset()
        store.OUTAGES.extend(["lookup_order"] * 2)
        tools = StuckCheck(call_tool)
        first, second = (tools("lookup_order", {"order_id": "A-1002"}) for _ in range(2))
        self.assertEqual(len(first["content"]), 1)
        self.assertIn("call escalate_to_human", second["content"][1]["text"])

    def test_two_different_wrong_numbers_are_not_stuck(self):
        store.reset()
        tools = StuckCheck(call_tool)
        first, second = (tools("lookup_order", {"order_id": o}) for o in ("A-9999", "A-9998"))
        self.assertTrue(first["isError"] and second["isError"])
        self.assertEqual(len(second["content"]), 1)  # no note to escalate: ask the customer for the number


if __name__ == "__main__":
    unittest.main()
