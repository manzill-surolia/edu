"""E1.1: the descriptions tell similar tools apart, and the schemas leave no room for guessing."""

import unittest

from claude_env import ScriptedClient, reply, text
from demo import tool_choice
from mcp_server.errors import read_result
from mcp_server.server import HANDLERS, call_tool
from mcp_server.tools import SIMILAR, TOOLS, for_claude, pick_tool


class ToolsTest(unittest.TestCase):
    def test_the_similar_tools_name_each_other(self):
        one, many = SIMILAR
        self.assertIn(many["name"], one["description"])
        self.assertIn(one["name"], many["description"])

    def test_a_search_shows_which_claim_is_which(self):
        found = read_result(call_tool("search_expenses", {"employee_id": "EMP-12", "month": "2026-11"}))["claims"]
        self.assertIn({"expense_id": "EX-204", "category": "train ticket", "amount": 84.5}, found)

    def test_every_tool_has_a_strict_schema_and_code_behind_it(self):
        self.assertEqual({t["name"] for t in TOOLS}, set(HANDLERS))
        for t in for_claude(TOOLS):
            self.assertTrue(t["strict"])
            self.assertFalse(t["input_schema"]["additionalProperties"])
            self.assertEqual(set(t["input_schema"]["required"]), set(t["input_schema"]["properties"]))

    def test_pick_tool_sends_the_tools_it_is_given(self):
        client = ScriptedClient(tool_choice.SCRIPT)
        self.assertEqual(pick_tool(client, "What is the status of EX-204?", TOOLS), "get_expense")
        self.assertEqual(client.requests[0]["tools"], for_claude(TOOLS))

    def test_an_answer_without_a_tool_is_reported(self):
        self.assertEqual(pick_tool(ScriptedClient([reply("end_turn", text("Hello"))]), "Hi", TOOLS), "no tool")


if __name__ == "__main__":
    unittest.main()
