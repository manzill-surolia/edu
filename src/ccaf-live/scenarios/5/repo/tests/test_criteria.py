"""S5.2: noise is measured per category, on findings that people have judged."""

import unittest

from review.criteria import noise_by_category, past_findings, reported_ids, switch_off
from runner.claude_cli import load_prompt


class CriteriaTest(unittest.TestCase):
    def test_only_the_noisy_categories_are_switched_off(self):
        rates = noise_by_category(past_findings())
        self.assertEqual(rates["comments"], 0.75)
        self.assertEqual(switch_off(rates), ["comments", "style"])

    def test_the_explicit_prompt_names_what_to_report_and_what_to_skip(self):
        prompt = load_prompt("criteria")
        for words in ("- bug:", "- security:", "- comments:", "Skip style"):
            self.assertIn(words, prompt)
        self.assertNotIn("conservative", prompt)

    def test_notes_for_people_do_not_reach_claude(self):
        self.assertNotIn("<!--", load_prompt("criteria"))

    def test_ids_that_were_not_sent_are_ignored(self):
        some = past_findings()[:2]
        self.assertEqual(reported_ids("", "criteria/vague", some), {"F01", "F02"})


if __name__ == "__main__":
    unittest.main()
