"""S5.2: noise is measured per category, on findings that people have judged."""

import unittest

from review import criteria
from review.criteria import noise_by_category, past_findings, reported_ids, switch_off
from runner.claude_cli import ROOT, load_prompt
from tests.helpers import sent_by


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

    def test_both_prompts_run_without_other_criteria(self):
        # At the root there is no CLAUDE.md, and neither run gets REVIEW.md: only the prompt differs.
        calls = sent_by(criteria.main)
        snippets = "\n\n".join(f"[{f['id']}]\n{f['code']}" for f in past_findings())  # no labels
        self.assertEqual([stdin for _, stdin, _ in calls], [snippets, snippets])
        for cmd, _, cwd in calls:
            self.assertEqual(cwd, ROOT)
            self.assertNotIn("--append-system-prompt", cmd)
        self.assertFalse((ROOT / "CLAUDE.md").exists())

    def test_ids_that_were_not_sent_are_ignored(self):
        some = past_findings()[:2]
        self.assertEqual(reported_ids("", "criteria/vague", some), {"F01", "F02"})


if __name__ == "__main__":
    unittest.main()
