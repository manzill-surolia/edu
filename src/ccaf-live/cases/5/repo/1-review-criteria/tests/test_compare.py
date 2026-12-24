"""C5.1: false positives and missed bugs are counted from the labels, and a review that failed is never a clean one."""

import re
import unittest

from demo.stand_in import added_lines, stand_in
from evals.compare import FIRST, LABELS, diff_of, place, score
from review.command import NEW_PROMPT, OLD_PROMPT, build_command
from review.findings import as_comment, findings, why_unfinished
from review.standards import for_claude, history
from tests.test_standards import without


def review(name: str, standards: str | None = None) -> list[dict]:
    """The scripted review of one pull request: the old set-up, or the new one with these standards."""
    command = build_command(OLD_PROMPT) if standards is None else build_command(NEW_PROMPT, standards)
    return findings(stand_in(command, diff_of(name)))


def finding(file: str, line: int, category: str, text: str = "x") -> dict:
    return {"location": {"file": file, "line": line}, "code_snippet": "", "explanation": text, "suggested_fix": "y",
            "category": category, "severity": "HIGH"}


def envelope(**fields) -> dict:
    return {"subtype": "success", "is_error": False, "structured_output": {"issues": [], "summary": ""}} | fields


class CompareTest(unittest.TestCase):
    def test_the_same_call_is_left_out_in_a_route_and_reported_in_a_job(self):
        self.assertIn("Missing error handling on User.create()", str(review(FIRST)))  # the case study's false positive
        self.assertEqual(review(FIRST, for_claude()), [])
        self.assertEqual([place(issue) for issue in review("103-import-users", for_claude())], ["jobs/import_users.js:8"])

    def test_without_its_rule_the_false_positive_is_back(self):
        again = review(FIRST, without(for_claude(), "express_middleware"))
        self.assertEqual([issue["category"] for issue in again], ["unhandled_exception"])

    def test_a_new_rule_removes_the_finding_that_is_left(self):
        rule = "\n### sql_from_a_fixed_list\n\nLeave it out.\n\n```javascript\n// OK\n```\n\n## Never report"
        standards = without(for_claude(), "sql_from_a_fixed_list")  # you may have written it already, see the README
        self.assertEqual(len(review("102-order-list", standards)), 2)
        kept = score({"102-order-list": review("102-order-list", standards.replace("\n## Never report", rule))})
        self.assertEqual((len(kept.false), len(kept.bugs), len(kept.missed)), (0, 1, 0))

    def test_a_silent_review_has_no_false_positives_and_misses_every_bug(self):
        silent = score({name: [] for name in LABELS})
        self.assertEqual((silent.posted, len(silent.false), len(silent.missed)), (0, 0, 4))

    def test_the_right_line_for_the_wrong_reason_is_not_the_bug(self):
        wrong = score({"102-order-list": [finding("api/routes/orders.js", 13, "inconsistent_pattern")]})
        self.assertEqual((len(wrong.bugs), len(wrong.missed), len(wrong.unlabelled)), (0, 1, 1))

    def test_one_bug_reported_twice_counts_once(self):
        lines = [finding("api/routes/shipping.js", line, "race_condition") for line in (5, 6)]
        twice = score({"105-ship-order": lines})
        self.assertEqual((twice.posted, len(twice.bugs), len(twice.false)), (2, 1, 0))

    def test_every_label_points_at_a_line_of_its_diff(self):
        for name, labels in LABELS.items():
            lines = {(file, number) for file, number, code in added_lines(diff_of(name)) if code.strip()}
            for label in labels:
                self.assertLessEqual({(label["file"], n) for n in label["lines"]}, lines, name)

    def test_the_test_pull_requests_are_new_to_the_standards(self):
        standards = for_claude()
        for name in LABELS:
            self.assertNotIn(int(name.split("-")[0]), {item["pr"] for item in history()})
            for _, _, code in added_lines(diff_of(name)):
                if len(code.strip()) > 10:  # a copied line would only test copying
                    self.assertNotIn(code.strip(), standards)

    def test_the_labels_are_not_sent(self):
        sent = " ".join(build_command(NEW_PROMPT, for_claude())) + "".join(map(diff_of, LABELS))
        for label in (one for labels in LABELS.values() for one in labels):
            self.assertNotIn(label["bug"] or label["why"], sent)


class FindingsTest(unittest.TestCase):
    def test_an_unfinished_review_is_not_an_empty_one(self):
        self.assertEqual(findings(envelope()), [])
        for broken in ({}, None, [], envelope(subtype="error_max_turns"), envelope(is_error=True, result="Not logged in"),
                       envelope(structured_output=None), envelope(structured_output=[]), envelope(structured_output={"issues": None})):
            self.assertIsNone(findings(broken), broken)
            self.assertTrue(why_unfinished(broken))

    def test_the_text_of_a_review_cannot_start_a_github_command(self):
        line = as_comment(finding("a,b.js", 3, "logic_error", "one\n::error::two"))
        self.assertNotRegex(line, re.compile(r"^::error", re.M))
        self.assertIn("file=a%2Cb.js,line=3", line)
        self.assertIn("one%0A", line)


if __name__ == "__main__":
    unittest.main()
