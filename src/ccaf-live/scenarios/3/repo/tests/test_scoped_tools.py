"""S3.3: each role has its own tools, and verify_fact does one narrow thing."""

import json
import unittest

from claude_env import ScriptedClient, reply, text, tool_use
from coordinator.follow_up import follow_up
from demo.copied_number import FINDINGS, HEAT_PLAN, QUESTION, SCRIPT
from subagents.runner import run_subagent
from subagents.synthesis import check_and_draft
from subagents.team import TEAM
from tools.scoped import TOOLS_FOR, call_tool
from tools.verify_fact import verify_fact


class ScopedToolsTest(unittest.TestCase):
    def test_each_subagent_is_sent_only_its_own_tools(self):
        for name, who in TEAM.items():
            client = ScriptedClient([reply("end_turn", text("Done."))])
            run_subagent(client, who, "Hello")
            self.assertEqual([t["name"] for t in client.requests[0].get("tools", [])], TOOLS_FOR[name])
        self.assertNotIn("search_web", TOOLS_FOR["synthesis"])

    def test_a_call_outside_the_list_is_refused(self):
        client = ScriptedClient([reply("tool_use", tool_use("x", "search_web", {"query": "trees"})), reply("end_turn", text("Done."))])
        run_subagent(client, TEAM["synthesis"], "Hello")
        result = client.requests[1]["messages"][2]["content"][0]
        self.assertTrue(result["is_error"])
        self.assertEqual(json.loads(result["content"])["errorCategory"], "permission")

    def test_verify_fact_catches_the_copied_number(self):
        self.assertFalse(verify_fact(HEAT_PLAN, "289")["found"])
        self.assertTrue(verify_fact(HEAT_PLAN, "298")["found"])

    def test_a_part_of_a_number_is_not_the_number(self):
        for wrong, right in (("12", "412"), ("$1", "$1.8 million"), ("8 million", "$1.1 million")):
            self.assertEqual([verify_fact(HEAT_PLAN, value)["found"] for value in (wrong, right)], [False, True])

    def test_verify_fact_can_not_open_a_new_source(self):
        result = call_tool("verify_fact", {"url": "https://example.net/new", "value": "1"}, TOOLS_FOR["synthesis"])
        self.assertTrue(result["is_error"])

    def test_open_questions_come_back_apart_from_the_draft(self):
        draft, checks = check_and_draft(ScriptedClient(SCRIPT), QUESTION, FINDINGS)
        self.assertEqual((len(draft["open_questions"]), checks), (1, 4))

    def test_the_answer_to_an_open_question_gets_into_the_final_draft(self):
        client = ScriptedClient(SCRIPT)
        draft, _ = check_and_draft(client, QUESTION, FINDINGS)
        final, checks = follow_up(client, QUESTION, draft)
        again = client.requests[5]["messages"][0]["content"]  # synthesis starts empty, so all of it must be in here
        self.assertIn(draft["draft"], again)
        self.assertIn("31% of 900 residents", again)
        self.assertEqual((final["open_questions"], checks), ([], 1))
        self.assertIn("31%", final["draft"])

    def test_a_draft_without_open_questions_needs_no_second_round(self):
        draft = {"draft": "Trees help.", "open_questions": []}
        self.assertEqual(follow_up(ScriptedClient([]), QUESTION, draft), (draft, 0))


if __name__ == "__main__":
    unittest.main()
