"""S3.1: subagents start empty, and only their last message comes back."""

import unittest

from claude_env import ScriptedClient, reply, text, tool_use
from coordinator.agent_tool import agent_tool
from coordinator.loop import SYSTEM, run_coordinator
from demo.budget_question import MENTIONS_BUDGET, REQUEST, SCRIPT, TREES


def ask(script: list):
    client = ScriptedClient(script)
    return client, run_coordinator(client, REQUEST, system=SYSTEM, tool=agent_tool("web-search", "document-analysis", "synthesis"))


class CoordinatorTest(unittest.TestCase):
    def test_the_coordinator_can_only_delegate(self):
        client, answer = ask(SCRIPT)
        self.assertEqual([t["name"] for t in client.requests[0]["tools"]], ["Agent"])
        self.assertEqual((answer.finished, answer.delegated), (True, 3))

    def test_a_subagent_starts_with_its_prompt_and_nothing_else(self):
        client, _ = ask(SCRIPT)
        first = client.requests[1]  # web-search's first request
        self.assertNotIn(REQUEST, str(first))
        self.assertEqual(first["messages"][0]["content"], SCRIPT[0].content[1].input["prompt"])

    def test_synthesis_knows_the_findings_only_because_they_are_in_its_prompt(self):
        client, _ = ask(SCRIPT)
        prompt = client.requests[6]["messages"][0]["content"]
        self.assertIn(TREES, prompt)
        self.assertTrue(MENTIONS_BUDGET.search(prompt))

    def test_all_results_go_back_in_one_message_without_the_pages(self):
        client, _ = ask(SCRIPT)
        results = client.requests[5]["messages"][2]["content"]
        self.assertEqual([r["tool_use_id"] for r in results], ["a1", "a2"])
        self.assertEqual(results[0]["content"], TREES)

    def test_a_subagent_that_stops_early_says_its_topic_is_not_covered(self):
        call = tool_use("a1", "Agent", {"subagent_type": "web-search", "description": "Trees", "prompt": "Trees?"})
        client, _ = ask([reply("tool_use", call), reply("max_tokens", text("Trees are")), reply("end_turn", text("No data."))])
        result = client.requests[2]["messages"][2]["content"][0]
        self.assertTrue(result["is_error"])
        self.assertIn("not covered", result["content"])


if __name__ == "__main__":
    unittest.main()
