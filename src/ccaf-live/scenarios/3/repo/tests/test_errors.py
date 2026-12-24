"""Searches: "no answer" and "nothing found" never look alike."""

import json
import unittest
from unittest import mock

from claude_env import ScriptedClient, reply, text, tool_use
from coordinator.recovery import report_up, research
from demo.search_outage import OUTAGE, REQUEST, SCRIPT
from sources import library
from tools.errors import ATTEMPTS, SearchLog, ToolError
from tools.scoped import call_tool

CALL = tool_use("a1", "Agent", {"subagent_type": "web-search", "description": "Deaths", "prompt": "Search for heat deaths."})


def search(query: str) -> tuple[bool, dict]:
    result = call_tool("search_web", {"query": query}, ["search_web"])
    return result["is_error"], json.loads(result["content"])


class ErrorsTest(unittest.TestCase):
    def setUp(self):
        library.OUTAGES.update(OUTAGE)
        self.addCleanup(library.OUTAGES.clear)

    def test_nothing_found_is_a_normal_answer(self):
        self.assertEqual(search("drinking fountains"), (False, {"status": "answered", "results": []}))

    def test_a_timeout_is_an_error_that_says_what_was_tried(self):
        failed, info = search("heat deaths by age")
        self.assertTrue(failed)
        self.assertEqual((info["failure_type"], info["attempted_query"], info["attempts"]), ("timeout", "heat deaths by age", ATTEMPTS))

    def test_the_alternatives_fit_any_search(self):
        _, info = search("mortality by city")
        for name in library.document_names():
            self.assertIn(name, str(info["alternatives"]))

    def test_the_same_search_again_replaces_its_failure(self):
        searches = SearchLog()
        for _ in range(2):
            self.assertRaises(ToolError, searches.search, "heat deaths")
        self.assertEqual(len(searches.failures), 1)
        library.OUTAGES.clear()  # the service is back
        searches.search("heat deaths")
        self.assertEqual(searches.failures, [])

    def test_a_short_timeout_never_leaves_the_subagent(self):
        with mock.patch.object(library, "search", side_effect=[TimeoutError("slow"), []]):
            searches = SearchLog()
            self.assertEqual(searches.search("trees")["status"], "answered")
        self.assertEqual(searches.failures, [])

    def test_a_subagent_with_no_answered_search_has_failed(self):
        client = ScriptedClient([reply("tool_use", tool_use("w1", "search_web", {"query": "heat deaths"})),
                                 reply("end_turn", text("The search did not answer."))])
        self.assertEqual(report_up(client, CALL)["status"], "failed")

    def test_the_coverage_notes_keep_the_two_kinds_apart(self):
        client = ScriptedClient(SCRIPT)
        _, notes = research(client, REQUEST)
        self.assertEqual(notes, ["searched, nothing found: drinking fountains", "NOT REACHED (timeout, 3 attempts): heat deaths by age"])
        first_report = json.loads(client.requests[3]["messages"][2]["content"][0]["content"])
        self.assertEqual(first_report["status"], "partial")

    def test_another_source_is_tried_only_after_a_failure(self):
        lines = []
        research(ScriptedClient(SCRIPT), REQUEST, log=lines.append)
        steps = [line[:3] for line in lines if line.startswith("[")]
        self.assertLess(steps.index("[3]"), steps.index("[5]"))


if __name__ == "__main__":
    unittest.main()
