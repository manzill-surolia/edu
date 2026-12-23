"""The whole pipeline: the parts of the five exam pages work together in one run."""

import json
import unittest

from claude_env import ScriptedClient, reply
from coordinator.pipeline import run_pipeline
from demo import pipeline_replies as demo
from demo.findings_replies import MADE_UP
from demo.shared import SURVEY, agent_call, as_json

SECTIONS = ["WELL ESTABLISHED", "CONTESTED", "ONE SOURCE ONLY", "NOT COVERED"]


def run(script: list) -> tuple[ScriptedClient, str, list[str]]:
    client = ScriptedClient(script)
    return client, *run_pipeline(client, demo.QUESTION, demo.slow_search)


class PipelineTest(unittest.TestCase):
    def test_every_part_of_the_question_ends_up_in_the_right_section(self):
        _, report, problems = run(demo.SCRIPT)
        self.assertEqual(problems, [])
        places = [report.index(heading) for heading in SECTIONS]
        self.assertEqual(places, sorted(places))
        established, contested, one_source, not_covered = (
            report[start:end] for start, end in zip(places, [*places[1:], None]))
        self.assertIn("28%: https://example.org/studies/hybrid-trial", established)  # read before the timeout
        self.assertIn("9%: https://example.com/reports/remote-output", contested)
        self.assertIn("6%: https://example.org/data/service-desk-panel", contested)
        self.assertIn("20%: mentoring-review.pdf", one_source)
        self.assertIn("Sick days", not_covered)

    def test_three_calls_in_one_response_get_three_results_in_one_message(self):
        client, _, _ = run(demo.SCRIPT)
        results = client.requests[-3]["messages"][2]["content"]
        self.assertEqual([(r["tool_use_id"], r["is_error"]) for r in results], [("c1", True), ("c2", False), ("c3", False)])

    def test_the_synthesis_brief_has_the_coordinators_words_and_every_finding(self):
        client, _, _ = run(demo.SCRIPT)
        brief = client.requests[-2]["messages"][0]["content"]
        for part in ("one measured volunteers", "Contested: ", '"F1"', '"F5"', "council-staff-survey.pdf"):
            self.assertIn(part, brief)

    def test_a_failure_that_no_gap_names_is_a_problem(self):
        _, _, problems = run([*demo.SCRIPT[:-1], as_json(coverage_gaps=[])])
        self.assertEqual(problems, ["web-search failed, and no gap names it"])

    def test_a_synthesis_that_refuses_does_not_end_the_run(self):
        _, report, problems = run([*demo.SCRIPT[:-2], reply("refusal"), demo.SCRIPT[-1]])
        self.assertIn("NOT COVERED", report)
        self.assertEqual(problems, ["no synthesis"])

    def test_no_synthesis_before_the_research(self):
        client, _, _ = run([reply("tool_use", agent_call("c1", "synthesis", "Combine", "Answer the question.")), demo.SCRIPT[-1]])
        self.assertEqual(len(client.requests), 2)  # both from the coordinator: the subagent never ran
        self.assertIn("do the research first", client.requests[1]["messages"][2]["content"][0]["content"])

    def test_the_coordinator_hears_about_a_rejected_finding(self):
        client, _, _ = run([reply("tool_use", agent_call("c1", "document-analyst", "Read", "Read both documents.")),
                            as_json(findings=[SURVEY, MADE_UP], conflicts=[]), demo.SCRIPT[-1]])
        sent = json.loads(client.requests[-1]["messages"][2]["content"][0]["content"])
        self.assertEqual(sent["rejected"], ["the excerpt is not in the source: Mentors prefer to meet in person."])


if __name__ == "__main__":
    unittest.main()
