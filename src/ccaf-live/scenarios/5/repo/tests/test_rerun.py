"""S5.5: a finding is known by its place and kind, not by its line."""

import unittest

from review.rerun import is_repeat, posted_findings, rerun_schema, review_again
from review.sources import SECOND_PUSH
from tests.helpers import sent_by


class RerunTest(unittest.TestCase):
    def setUp(self):
        self.posted = posted_findings()
        self.card_log = next(f for f in self.posted if f["category"] == "security")

    def test_the_earlier_findings_and_the_review_rules_are_sent(self):
        [(cmd, _, cwd)] = sent_by(lambda: review_again(self.posted))
        for finding in self.posted:
            self.assertIn(finding["issue"], cmd[2])  # the prompt
        self.assertIn("--append-system-prompt", cmd)
        self.assertEqual(cwd, SECOND_PUSH)  # in the shop, so shop/CLAUDE.md loads

    def test_a_moved_line_is_still_a_repeat(self):
        moved = self.card_log | {"line": 99, "issue": "worded differently"}
        self.assertTrue(is_repeat(moved, self.posted, {self.card_log["id"]: "still_open"}))

    def test_no_answer_about_an_old_finding_counts_as_open(self):
        self.assertTrue(is_repeat(self.card_log, self.posted, {}))

    def test_a_fixed_bug_that_comes_back_is_reported_again(self):
        self.assertFalse(is_repeat(self.card_log, self.posted, {self.card_log["id"]: "fixed"}))

    def test_old_and_new_are_two_separate_answers(self):
        self.assertEqual(rerun_schema()["required"], ["earlier", "findings"])


if __name__ == "__main__":
    unittest.main()
