"""S1.5: exact values survive from one message to the next, warehouse data doesn't reach Claude."""

import unittest

from agent.case_facts import CaseFacts, next_request, not_in_facts
from agent.loop import PREFIX
from agent.support_agent import Conversation
from backend import store
from claude_env import ScriptedClient
from demo.long_case import TURNS
from mcp_server.errors import read_result
from mcp_server.server import call_tool


class FactsTest(unittest.TestCase):
    def setUp(self):
        store.reset()
        self.facts = CaseFacts()
        self.seen = self.use("lookup_order", order_id="A-1001")
        self.refund = self.use("process_refund", customer_id="C-501", order_id="A-1001", amount=47.5)

    def use(self, name: str, **args) -> dict:
        event = {"tool_name": PREFIX + name, "tool_response": call_tool(name, args)["content"]}
        return self.facts.after_tool(event)

    def test_claude_sees_five_fields_of_an_order(self):
        order = read_result(self.seen["hookSpecificOutput"]["updatedToolOutput"])
        self.assertEqual(list(order), ["order_id", "item", "total", "status", "delivered"])

    def test_a_refund_reaches_claude_in_the_same_format_as_an_order(self):
        refund = read_result(self.refund["hookSpecificOutput"]["updatedToolOutput"])
        self.assertEqual((refund["status"], refund["created"]), ("approved", "2026-12-15"))
        self.assertEqual(self.facts.refunds, [refund])

    def test_the_facts_come_first_and_the_question_last(self):
        request = next_request(self.facts, ["customer: my lamp is broken"], "What did I get back?")
        self.assertTrue(request.startswith("<case_facts>") and request.endswith("What did I get back?"))
        self.assertIn("47.5", request)

    def test_a_made_up_amount_is_caught(self):
        self.assertEqual(not_in_facts("You got $47.50 back, reference R-001.", self.facts), [])
        self.assertEqual(not_in_facts("You got $74.50 back, reference R-009.", self.facts), ["$74.50", "R-009"])
        self.assertEqual(not_in_facts("Order A-100", self.facts), ["A-100"])  # a cut-off id is not the same id

    def test_the_full_agent_sends_the_facts_with_the_next_message(self):
        store.reset()
        client = ScriptedClient([r for _, script in TURNS for r in script])
        chat = Conversation(client)
        for message, _ in TURNS:
            chat.send(message)
        last = client.requests[-1]["messages"][0]["content"]
        self.assertTrue(last.startswith("<case_facts>"))
        for value in ("R-001", "H-001", "Chair A-1002 wobbles", "2026-12-05"):  # all the last question asks for
            self.assertIn(value, last)
        self.assertEqual(chat.unknown, [])


if __name__ == "__main__":
    unittest.main()
