"""E3.1: gaps may stay null, and an invented value is caught."""

import unittest

from jsonschema import Draft202012Validator

from claude_env import ScriptedClient, reply, text, tool_use
from extraction.extract import ask, extract
from extraction.verify import filled_gaps, not_in_source
from papers.corpus import make_corpus
from papers.library import EXAMPLES, FORMAT_TESTS, PAPERS
from schemas.study_record import FIELDS, OPTIONAL, SCHEMA

DESK, LIGHT, _ = PAPERS
RECORD = reply("tool_use", tool_use("t", "record_study", DESK["gold"]))


class ExtractTest(unittest.TestCase):
    def test_only_fields_a_paper_may_leave_out_allow_null(self):
        schema = Draft202012Validator(SCHEMA)
        self.assertTrue(schema.is_valid({**DESK["gold"], **dict.fromkeys(OPTIONAL)}))
        self.assertFalse(schema.is_valid({**DESK["gold"], "title": None}))
        self.assertEqual(SCHEMA["required"], list(FIELDS))  # a missing key can't be told from "not looked at"

    def test_every_label_fits_the_schema_and_its_own_text(self):
        for paper in [*PAPERS, *EXAMPLES, *FORMAT_TESTS, *make_corpus()]:
            Draft202012Validator(SCHEMA).validate(paper["gold"])
            self.assertEqual(not_in_source(paper["gold"], paper["text"]), [], paper["id"])

    def test_an_invented_value_is_caught(self):
        fake = {**LIGHT["gold"], "sample_size": 120, "funder": "Harbour Foundation"}
        self.assertEqual(filled_gaps(fake, LIGHT["gold"]), ["sample_size", "funder"])
        self.assertEqual(not_in_source(fake, LIGHT["text"]), ["sample_size", "funder"])

    def test_a_value_broken_over_two_lines_is_still_found(self):
        broken = DESK["text"].replace("Northfield Trust", "Northfield\nTrust")
        self.assertEqual(not_in_source(DESK["gold"], broken), [])

    def test_other_ways_to_write_a_number_or_month_are_found(self):
        text = DESK["text"].replace("Standing desks", "1,204 desks").replace("84", "1,204").replace("March", "Mar")
        found = {**DESK["gold"], "title": "1,204 desks and afternoon alertness", "sample_size": 1204}
        self.assertEqual(not_in_source(found, text), [])
        self.assertEqual(not_in_source({**found, "sample_size": 204}, text), ["sample_size"])

    def test_a_cut_off_reply_is_not_a_record(self):
        cut = reply("max_tokens", tool_use("t", "record_study", {"title": "Standing"}))
        self.assertIsNone(extract(ScriptedClient([cut, cut]), ask(DESK["text"])))

    def test_a_reply_without_a_call_is_asked_once_more_but_a_refusal_is_not(self):
        self.assertEqual(extract(ScriptedClient([reply("end_turn", text("Here it is")), RECORD]), "x"), DESK["gold"])
        self.assertIsNone(extract(ScriptedClient([reply("refusal"), RECORD]), "x"))


if __name__ == "__main__":
    unittest.main()
