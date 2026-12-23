"""S3.4: a claim must match its source, and a conflict must survive synthesis."""

import unittest

from claude_env import ScriptedClient
from demo.two_studies import DOCUMENT, DRAFT_1, DRAFT_2, SCRIPT, WEB
from provenance.claims import problem_with, with_ids
from provenance.conflicts import compare, problems_in, write_conclusions

FINDINGS = with_ids(WEB[:2] + DOCUMENT)


class ProvenanceTest(unittest.TestCase):
    def test_a_changed_quote_or_date_is_caught(self):
        self.assertIsNone(problem_with(WEB[0]))
        self.assertEqual(problem_with(WEB[2]), "the excerpt is not in the source")
        self.assertEqual(problem_with({**WEB[0], "published": "2020-01-01"}), "the date is not the source's date")

    def test_a_conflict_is_not_a_change_over_time(self):
        self.assertEqual(compare(FINDINGS), ([["F1", "F2"]], [["F3", "F4"]]))

    def test_two_sources_stay_a_conflict_whatever_their_years(self):
        pair = with_ids([WEB[0], {**WEB[1], "data_year": 2023}])  # single streets at 14:00 vs a whole-city day
        self.assertEqual(compare(pair), ([["F1", "F2"]], []))

    def test_an_unknown_year_still_counts_as_a_conflict(self):
        pair = with_ids([WEB[0], {**WEB[1], "data_year": None}])
        self.assertEqual(compare(pair), ([["F1", "F2"]], []))

    def test_two_values_from_one_source_are_no_conflict(self):
        self.assertEqual(compare(with_ids([WEB[2], {**WEB[2], "value": 11}])), ([], []))

    def test_a_draft_that_hides_one_side_is_sent_back(self):
        client = ScriptedClient(SCRIPT[-2:])
        draft, problems = write_conclusions(client, FINDINGS, [["F1", "F2"]], [])
        self.assertEqual((draft, problems), (DRAFT_2, []))
        self.assertIn("F1 and F2 disagree", client.requests[1]["messages"][0]["content"])

    def test_a_contested_number_can_not_also_be_established(self):
        both = {**DRAFT_2, "established": DRAFT_1["established"]}
        self.assertIn("F1 is contested: take it out of the established points", problems_in(both, FINDINGS, [["F1", "F2"]]))


if __name__ == "__main__":
    unittest.main()
