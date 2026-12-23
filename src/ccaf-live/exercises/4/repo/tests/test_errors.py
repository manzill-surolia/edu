"""E4.4: the coordinator gets a failure it can act on, and a gap can't go missing."""

import contextlib
import io
import json
import unittest
from unittest import mock

from claude_env import ScriptedClient, reply, text, tool_use
from demo import timeout_replies as demo
from demo.shared import agent_call
from errors.coverage import main, report_with_gaps, unnamed_gaps, update_failed
from errors.deadline import SubagentTimeout, with_deadline
from subagents.runner import run_subagent


class ErrorsTest(unittest.TestCase):
    def test_what_was_found_before_the_timeout_is_kept(self):
        partial = []
        search = with_deadline(partial, demo.SlowSearch())
        search("search_web", {"query": "hybrid trial staff resigned"})
        with self.assertRaises(SubagentTimeout) as stopped:
            search("search_web", {"query": "fully remote tickets per hour"})
        self.assertEqual(str(stopped.exception), "fully remote tickets per hour")
        self.assertEqual([p["source"] for p in partial], ["https://example.org/studies/hybrid-trial"])

    def test_the_coordinator_is_sent_type_query_and_partial_results(self):
        client = ScriptedClient(demo.SCRIPT)
        report_with_gaps(client, demo.QUESTION, demo.SlowSearch())
        web, documents = client.requests[-1]["messages"][-1]["content"]
        self.assertEqual((web["is_error"], documents["is_error"]), (True, False))  # one failure costs one report
        sent = json.loads(web["content"])
        self.assertEqual((sent["failure_type"], sent["attempted_query"]), ("timeout", "fully remote tickets per hour"))
        self.assertTrue(sent["is_retryable"])
        self.assertEqual(len(sent["partial_results"]), 1)
        self.assertIn("narrower brief", sent["alternatives"])

    def test_a_refusal_is_reported_like_a_timeout(self):
        script = [*demo.SCRIPT[:3], reply("refusal"), demo.SCRIPT[-1]]  # the document-analyst refuses
        report, errors, came_through, failed = report_with_gaps(ScriptedClient(script), demo.QUESTION, demo.SlowSearch())
        self.assertEqual([e["failure_type"] for e in errors], ["timeout", "refusal"])
        self.assertEqual([e["is_retryable"] for e in errors], [True, False])  # a refusal is not worth a retry
        self.assertNotIn("narrower brief", errors[1]["alternatives"])
        self.assertEqual(came_through, [])
        self.assertEqual(failed, {"web-search", "document-analyst"})
        self.assertEqual(unnamed_gaps(failed, report["coverage_gaps"]), ["document-analyst"])  # the script leaves it out

    def test_a_retry_that_works_closes_the_gap(self):
        report = {"statements": [], "coverage_gaps": []}
        script = [*demo.SCRIPT[:-1],
                  reply("tool_use", agent_call("c3", "web-search", "Output only", "Only: tickets closed per hour, fully remote.")),
                  reply("tool_use", tool_use("w3", "search_web", {"query": "fully remote tickets per hour"})),
                  reply("end_turn", text("- 9% more, 6% fewer")), reply("end_turn", text(json.dumps(report)))]
        seconds = iter([6, 60, 0, 0, 6])  # the retry's search answers in time
        failed = report_with_gaps(ScriptedClient(script), demo.QUESTION, lambda name, args: next(seconds))[3]
        self.assertEqual(failed, set())

    def test_a_success_in_the_same_response_does_not_hide_a_failure(self):
        calls = [agent_call("c1", "web-search", "Topic 1", "..."), agent_call("c2", "web-search", "Topic 2", "...")]
        failed = set()
        update_failed(failed, calls, [{"is_error": True}, {"is_error": False}])
        self.assertEqual(failed, {"web-search"})

    def test_a_wrong_file_name_goes_back_to_the_subagent_not_to_the_coordinator(self):
        client = ScriptedClient([reply("tool_use", tool_use("d1", "read_document", {"name": "mentoring.pdf"})),
                                 reply("tool_use", tool_use("d2", "read_document", {"name": "mentoring-review.pdf"})),
                                 reply("end_turn", text("- 20% less written feedback"))])
        self.assertEqual(run_subagent(client, "document-analyst", "Read the review."), "- 20% less written feedback")
        result = client.requests[1]["messages"][2]["content"][0]
        self.assertTrue(result["is_error"])
        self.assertIn("mentoring-review.pdf", result["content"])

    def test_an_invented_source_in_the_report_is_caught(self):
        invented = {"text": "Remote teams close 40% more tickets.", "sources": ["https://example.org/invented"]}
        report = {**demo.REPORT, "statements": [*demo.REPORT["statements"], invented]}
        output = io.StringIO()
        script = [*demo.SCRIPT[:-1], reply("end_turn", text(json.dumps(report)))]
        with mock.patch.object(demo, "SCRIPT", script), contextlib.redirect_stdout(output):
            main()
        self.assertIn("FAIL every source in the report is a real one", output.getvalue())


if __name__ == "__main__":
    unittest.main()
