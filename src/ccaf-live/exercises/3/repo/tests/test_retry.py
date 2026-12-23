"""E3.2: a retry carries the error, fixes formats, and stops when the value is absent."""

import unittest

from claude_env import ScriptedClient, reply, tool_use
from demo.retry_replies import DRAFT
from papers.library import PAPERS
from validation.retry import MAX_RETRIES, destination, extract_checked, tally
from validation.rules import problems

DESK, LIGHT, _ = PAPERS


def run(paper: dict, draft: dict, *answers: dict):
    client = ScriptedClient([reply("tool_use", tool_use("t", "record_study", a)) for a in answers])
    return client, extract_checked(client, paper, draft)


class RetryTest(unittest.TestCase):
    def test_the_retry_sends_document_failed_answer_and_exact_error(self):
        client, _ = run(DESK, DRAFT, DESK["gold"])
        sent = client.requests[0]["messages"][0]["content"]
        for part in (DESK["text"], '"published": "March 2024"', "'March 2024' does not match"):
            self.assertIn(part, sent)

    def test_a_format_error_is_fixed_and_accepted(self):
        _, result = run(DESK, DRAFT, DESK["gold"])
        self.assertEqual(result["fixed"], [("doi", "format"), ("published", "format")])
        self.assertEqual(destination(result), "accepted")

    def test_an_absent_value_gets_one_retry_and_then_a_person(self):
        client, result = run(LIGHT, LIGHT["gold"], LIGHT["gold"])
        self.assertEqual(len(client.requests), 1)
        self.assertEqual(result["absent"], [("sample_size", "missing")])
        self.assertEqual(destination(result), "human review")

    def test_a_value_that_stays_wrong_ends_after_the_last_retry(self):
        client, result = run(DESK, DRAFT, *[DRAFT] * MAX_RETRIES)
        self.assertEqual(len(client.requests), MAX_RETRIES)
        self.assertEqual(tally([result])["format", "open"], 2)
        self.assertEqual(destination(result), "human review")

    def test_a_month_that_does_not_exist_breaks_a_rule(self):
        for month in ("2024-13", "2024-00"):
            self.assertIn("published", problems({**DESK["gold"], "published": month}, DESK["text"]))

    def test_dropping_a_value_does_not_count_as_fixing_it(self):
        dropped = {**DESK["gold"], "doi": None}
        _, result = run(DESK, {**DESK["gold"], "doi": DRAFT["doi"]}, dropped, dropped)
        self.assertEqual(result["fixed"], [])
        self.assertEqual(result["open"], [("doi", "format")])


if __name__ == "__main__":
    unittest.main()
