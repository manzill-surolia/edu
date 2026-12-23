"""E4.5: a report can't drop one of two figures, average them, or hide that they disagree."""

import unittest

from claude_env import ScriptedClient
from demo import conflict_replies as demo
from demo.shared import MENTORING, SURVEY, TRIAL
from synthesis.conflicts import report_problems, research_report
from synthesis.report import render

FINDINGS = {"F1": TRIAL, "F2": demo.UP, "F3": demo.DOWN, "F4": SURVEY, "F5": MENTORING}


def problems_with(output_statement: dict) -> str:
    return "\n".join(report_problems([demo.RESIGN, output_statement, demo.FEEDBACK], FINDINGS))


class ConflictTest(unittest.TestCase):
    def test_both_figures_with_a_reason_are_fine(self):
        self.assertEqual(problems_with(demo.KEPT_BOTH), "")

    def test_picking_one_is_caught(self):
        self.assertIn("F3 is not used in any statement", problems_with(demo.PICKED_ONE))
        self.assertIn("percentage left out (6%)", problems_with({**demo.KEPT_BOTH, "text": "One study found 9% more."}))

    def test_an_average_is_caught(self):
        text = demo.KEPT_BOTH["text"] + " On average 1.5% more."
        self.assertIn("1.5% is not in the cited findings", problems_with({**demo.KEPT_BOTH, "text": text}))

    def test_a_conflict_without_an_explanation_is_caught(self):
        self.assertIn("the difference is not explained", problems_with({**demo.KEPT_BOTH, "difference": None}))

    def test_a_conflict_split_into_two_statements_is_caught(self):
        up = {"text": "9% more tickets.", "status": "single_source", "finding_ids": ["F2"], "difference": None}
        down = {"text": "6% fewer tickets.", "status": "single_source", "finding_ids": ["F3"], "difference": None}
        self.assertEqual(report_problems([demo.RESIGN, demo.KEPT_BOTH, demo.FEEDBACK], FINDINGS, [demo.CONFLICT]), [])
        problems = report_problems([demo.RESIGN, up, down, demo.FEEDBACK], FINDINGS, [demo.CONFLICT])
        self.assertEqual(problems, ["keep in one contested statement: " + ", ".join(demo.CONFLICT["sources"])])

    def test_a_conflict_filed_as_one_source_is_caught(self):
        self.assertIn("single_source, but it cites 2", problems_with({**demo.KEPT_BOTH, "status": "single_source"}))

    def test_an_average_in_the_explanation_is_caught(self):
        self.assertIn("1.5% in `difference`", problems_with({**demo.KEPT_BOTH, "difference": "The best estimate is 1.5% more."}))

    def test_synthesis_is_told_which_sources_conflict(self):
        client = ScriptedClient(demo.SCRIPT)
        research_report(client, demo.QUESTION, demo.BRIEFS)
        self.assertIn("Contested: " + ", ".join(demo.CONFLICT["sources"]), client.requests[4]["messages"][0]["content"])

    def test_a_second_bad_draft_is_marked_in_the_report(self):
        log = []
        research_report(ScriptedClient([*demo.SCRIPT[:5], demo.SCRIPT[4]]), demo.QUESTION, demo.BRIEFS, log=log.append)
        self.assertTrue(any(line.startswith("[4] report, NOT READY") for line in log))

    def test_the_report_puts_contested_findings_in_their_own_section(self):
        statements, problems, findings = research_report(ScriptedClient(demo.SCRIPT), demo.QUESTION, demo.BRIEFS)
        self.assertEqual(problems, [])
        established, contested = render(statements, findings).split("CONTESTED")
        self.assertNotIn("9%", established)
        for part in ("9%: https://example.com/reports/remote-output, 2024-11-18",
                     "6%: https://example.org/data/service-desk-panel, 2025-06-02", "Why they may differ"):
            self.assertIn(part, contested)


if __name__ == "__main__":
    unittest.main()
