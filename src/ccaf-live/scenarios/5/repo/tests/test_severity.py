"""S5.3: the levels are tested on new code, and stable is not the same as right."""

import re
import unittest

from review import severity
from review.severity import compare, snippets
from runner.claude_cli import REVIEW_RULES, ROOT
from tests.helpers import sent_by


class SeverityTest(unittest.TestCase):
    def setUp(self):
        self.rules = REVIEW_RULES.read_text(encoding="utf-8")

    def test_every_level_has_a_line_of_code(self):
        for level in ("high", "medium", "low"):
            self.assertRegex(self.rules, rf"(?m)^- {level}: .+ `.+`$")

    def test_every_example_has_a_reason_and_shows_the_format(self):
        examples = re.findall(r"<example>(.*?)</example>", self.rules, flags=re.S)
        self.assertEqual(len(examples), 3)
        for example in examples:
            self.assertIn("<why>", example)
            if "<severity>none</severity>" not in example:
                for part in ("<location>", "<issue>", "<severity>", "<fix>"):
                    self.assertIn(part, example)
        self.assertIn("<severity>none</severity>", examples[-1])  # the "say nothing" case

    def test_the_rules_under_test_are_the_ones_the_reviews_get(self):
        calls = sent_by(severity.main)
        self.assertEqual(["--append-system-prompt" in cmd for cmd, _, _ in calls], [False, False, True, True])
        # Every run starts where there is no CLAUDE.md, so REVIEW.md is the only difference between the pairs.
        self.assertEqual({cwd for _, _, cwd in calls}, {ROOT})
        self.assertFalse((ROOT / "CLAUDE.md").exists())

    def test_the_snippets_are_not_the_examples(self):
        for case in snippets():
            self.assertNotIn(case["code"].splitlines()[0], self.rules)

    def test_the_same_wrong_level_twice_is_stable_but_not_right(self):
        cases = [{"id": "A", "level": "medium"}]
        self.assertEqual(compare([{"A": "low"}, {"A": "low"}], cases), (1, 0))
        self.assertEqual(compare([{"A": "high"}, {"A": "medium"}], cases), (0, 0))


if __name__ == "__main__":
    unittest.main()
