"""E3.3: the examples cover every format, say why, and are not the papers we test on."""

import unittest

from claude_env import ScriptedClient
from demo.few_shot_replies import SCRIPT
from extraction.extract import SYSTEM
from extraction.few_shot import SCORED, correct_fields, with_examples
from extraction.scoring import same, wrong_fields
from papers.library import EXAMPLES, FORMAT_TESTS


class FewShotTest(unittest.TestCase):
    def test_the_prompt_has_each_example_with_its_reason(self):
        prompt = with_examples()
        self.assertTrue(prompt.startswith(SYSTEM))
        for e in EXAMPLES:
            self.assertIn(e["text"], prompt)
            self.assertIn(f"<why>{e['why']}</why>", prompt)

    def test_the_examples_cover_all_formats_and_no_test_paper(self):
        shown = {f for e in EXAMPLES for f in e["format"]}
        self.assertEqual(shown, {f for p in FORMAT_TESTS for f in p["format"]})
        self.assertFalse({p["text"] for p in FORMAT_TESTS} & {e["text"] for e in EXAMPLES})

    def test_the_score_names_the_wrong_field(self):
        gold = FORMAT_TESTS[1]["gold"]
        self.assertEqual(wrong_fields({**gold, "sample_size": 95}, gold, SCORED), ["sample_size"])
        self.assertEqual(wrong_fields(None, gold, SCORED), list(SCORED))

    def test_a_value_that_came_back_null_is_reported_as_null(self):
        lines = []
        self.assertEqual(correct_fields(ScriptedClient(SCRIPT), SYSTEM, log=lines.append), 12)
        self.assertIn("inline citations + table: wrong: sample_size (null)", lines)

    def test_the_order_of_citations_does_not_matter_and_null_is_not_a_word(self):
        cited = FORMAT_TESTS[0]["gold"]["cited_works"]
        self.assertTrue(same("cited_works", cited[::-1], cited))
        self.assertTrue(same("funder", "The Northfield Trust", "Northfield Trust"))
        self.assertFalse(same("funder", "None", None))


if __name__ == "__main__":
    unittest.main()
