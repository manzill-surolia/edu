"""E4.1: a subagent sees its brief and nothing else, and no synthesis runs without the findings."""

import unittest

from claude_env import ScriptedClient, reply, text
from coordinator.agent_sdk import subagents_only
from coordinator.delegate import missing_from, run_team
from demo import delegate_replies
from demo.shared import agent_call


class DelegateTest(unittest.TestCase):
    def setUp(self):
        self.client = ScriptedClient(delegate_replies.SCRIPT)
        self.answer, self.record = run_team(self.client, delegate_replies.QUESTION)

    def test_the_coordinator_has_one_tool_and_synthesis_has_none(self):
        self.assertEqual([t["name"] for t in self.client.requests[0]["tools"]], ["Agent"])
        self.assertNotIn("tools", self.client.requests[8])

    def test_a_subagent_starts_with_its_brief_only(self):
        web_search = self.client.requests[1]
        self.assertEqual(web_search["messages"][0]["content"], self.record[0]["brief"])
        self.assertNotIn(delegate_replies.QUESTION, str(web_search))

    def test_findings_above_is_refused_and_the_reason_goes_back(self):
        refused = self.record[2]
        self.assertEqual((refused["agent"], refused["ran"]), ("synthesis", False))
        result = self.client.requests[7]["messages"][6]["content"][0]  # the answer to the third Agent call
        self.assertTrue(result["is_error"])
        self.assertIn("council-staff-survey.pdf", result["content"])

    def test_naming_the_sources_without_the_findings_is_refused(self):
        brief = "Combine the findings above from https://example.org/studies/hybrid-trial."
        report = "28% fewer resignations. https://example.org/studies/hybrid-trial, 2025-03-10"
        self.assertEqual(missing_from(brief, [report]), ["28%"])

    def test_a_synthesis_before_any_research_is_refused_too(self):
        client = ScriptedClient([reply("tool_use", agent_call("c1", "synthesis", "Combine", "Answer the question.")),
                                 reply("end_turn", text("No findings yet."))])
        self.assertFalse(run_team(client, "Hello")[1][0]["ran"])

    def test_a_subagent_that_refuses_does_not_end_the_run(self):
        client = ScriptedClient([reply("tool_use", agent_call("c1", "web-search", "Studies", "Find studies.")), reply("refusal"),
                                 reply("end_turn", text("I have no studies to report."))])
        answer, record = run_team(client, "Hello")
        self.assertEqual((answer, record[0]["ran"]), ("I have no studies to report.", False))
        self.assertIn("stopped early: refusal", record[0]["report"])


class SdkHookTest(unittest.IsolatedAsyncioTestCase):
    async def test_only_a_subagent_may_use_the_research_tools(self):
        denied = await subagents_only({"tool_name": "mcp__research__search_web"}, None, None)
        self.assertEqual(denied["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(await subagents_only({"agent_id": "a1"}, None, None), {})


if __name__ == "__main__":
    unittest.main()
