"""C4.1: the new descriptions tell the three tools apart, and only the descriptions changed."""

import importlib.util
import json
import unittest

from agent.explore import QUESTIONS, SETUPS, explore, score
from claude_env import ScriptedClient, reply, text, tool_use
from demo.scripted_claude import scripted_claude
from mcp_server.tool_descriptions import AFTER, BEFORE, DEFINED, FIELD, TEXT, USED

USES = QUESTIONS[0]  # the case study's question


def ask(item: dict, tools: list[dict], script=None):
    client = ScriptedClient(script or [scripted_claude] * 3)
    return explore(client, item, tools), client


class DescriptionTest(unittest.TestCase):
    def test_only_the_descriptions_differ(self):
        def rest(tools):
            return [{key: value for key, value in tool.items() if key != "description"} for tool in tools]
        self.assertEqual(rest(BEFORE), rest(AFTER))

    def test_each_new_description_has_every_part_and_names_the_other_two(self):
        for tool in AFTER:
            field = FIELD[tool["name"]]
            for part in ("PURPOSE:", f"INPUT: {field}", "OUTPUT:", "EXAMPLES:", "BOUNDARIES:", "DO NOT use it for:"):
                self.assertIn(part, tool["description"])
            for other in {DEFINED, TEXT, USED} - {tool["name"]}:
                self.assertIn(f"use {other}", tool["description"].split("DO NOT use it for:")[1])
            self.assertLess(len(tool["description"]), 2048)  # Claude Code cuts off a long one (at 4,096 since v2.1.296)

    def test_no_labelled_question_is_copied_into_a_description(self):
        words = json.dumps(AFTER)
        for item in QUESTIONS:  # or the comparison would only test copying
            self.assertNotIn(item["question"], words)
            self.assertNotIn(item["name"], words)
        self.assertEqual({item["tool"] for item in QUESTIONS}, {DEFINED, TEXT, USED})  # every kind of question is tried

    def test_before_the_answer_is_full_of_noise_and_not_complete(self):
        done, _ = ask(USES, BEFORE)
        self.assertEqual((done.run.calls[0][0], done.right_tool, len(done.found)), (TEXT, False, 17))
        self.assertEqual(done.missed, ["teamcal/invites.py:6", "teamcal/invites.py:11"])

    def test_after_every_match_is_a_use_and_none_is_missing(self):
        done, client = ask(USES, AFTER)
        self.assertEqual((done.run.calls, done.right_tool), ([(USED, {"symbol": "UserService"})], True))
        self.assertEqual(sorted(done.found), sorted(USES["places"]))
        self.assertEqual(client.requests[0]["tools"], AFTER)  # the new words really went out
        self.assertEqual(client.requests[1]["messages"][2]["content"][0]["tool_use_id"], "t1")

    def test_the_new_words_do_not_take_over_the_other_questions(self):
        after = [ask(item, AFTER)[0] for item in QUESTIONS]
        self.assertTrue(all(done.right_tool for done in after))
        self.assertEqual("right tool 5 of 5, places 16 of 16, noise 0", score(after))
        before = [ask(item, BEFORE)[0] for item in QUESTIONS]
        self.assertEqual("right tool 2 of 5, places 14 of 16, noise 14", score(before))

    def test_the_pick_depends_on_the_words_that_were_sent(self):
        mixed = [old if old["name"] == USED else new for old, new in zip(BEFORE, AFTER)]
        self.assertFalse(ask(USES, mixed)[0].right_tool)  # one vague description is enough to lose the question

    def test_a_failed_a_cut_off_and_an_empty_run_are_not_counted_as_right(self):
        call = reply("tool_use", tool_use("t1", USED, {"symbol": None}))
        failed, client = ask(USES, AFTER, [call, reply("end_turn", text("I can't tell."))])
        self.assertTrue(client.requests[1]["messages"][2]["content"][0]["is_error"])
        self.assertEqual((failed.found, len(failed.missed)), ({}, 8))
        for last in (reply("max_tokens", text("The class is")), reply("refusal"), reply("end_turn")):
            self.assertFalse(ask(USES, AFTER, [call, last])[0].right_tool)
        self.assertFalse(ask(USES, AFTER, [reply("end_turn", text("Everywhere."))])[0].right_tool)  # no tool at all

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "needs: pip install -r requirements.txt")
    def test_the_mcp_server_offers_the_new_descriptions_word_for_word(self):
        import asyncio

        from mcp import Client

        from mcp_server.server import build

        async def talk():
            async with Client(build()) as client:
                listed = (await client.list_tools()).tools
                return listed, await client.call_tool(USED, {"symbol": "UserService"}), await client.call_tool(USED, {})

        listed, found, wrong = asyncio.run(talk())
        self.assertEqual([(t.name, t.description, t.input_schema) for t in listed],
                         [(t["name"], t["description"], t["input_schema"]) for t in AFTER])
        self.assertEqual((json.loads(found.content[0].text)["total"], found.is_error, wrong.is_error), (8, False, True))


if __name__ == "__main__":
    unittest.main()
