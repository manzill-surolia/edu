"""E4.3: an excerpt must be real, and every statement keeps its source."""

import unittest

from claude_env import ScriptedClient, reply
from demo import findings_replies as demo
from demo.shared import MENTORING, SURVEY, TRIAL
from findings.attribution import INSTRUCTIONS, citation_problems, cite
from findings.collect import collect, not_in_source
from findings.schema import FINDINGS_SCHEMA, STATEMENTS_SCHEMA
from synthesis.drafts import synthesise

FINDINGS = {"F1": TRIAL, "F2": SURVEY, "F3": MENTORING}


def statement(text: str, *ids: str) -> dict:
    return {"text": text, "finding_ids": list(ids)}


class AttributionTest(unittest.TestCase):
    def test_content_and_metadata_are_apart(self):
        fields = FINDINGS_SCHEMA["properties"]["findings"]["items"]["properties"]
        self.assertEqual(list(fields["content"]["properties"]), ["claim", "evidence"])
        self.assertEqual(list(fields["metadata"]["properties"]), ["source", "published"])

    def test_a_made_up_excerpt_and_a_wrong_or_lost_date_are_caught(self):
        self.assertEqual(not_in_source(demo.MADE_UP), "the excerpt is not in the source")
        self.assertEqual(not_in_source({**TRIAL, "metadata": {**TRIAL["metadata"], "published": "2020-01-01"}}),
                         "wrong or missing publication date")
        self.assertEqual(not_in_source({**TRIAL, "metadata": {**TRIAL["metadata"], "published": None}}),
                         "wrong or missing publication date")
        self.assertEqual([not_in_source(f) for f in FINDINGS.values()], ["", "", ""])

    def test_a_percentage_under_the_wrong_source_is_caught(self):
        problems = citation_problems([statement("Resignations fell by 28%.", "F3"), statement("25% less.", "F1", "F2")], FINDINGS)
        self.assertEqual(problems, ["28% is not in the cited findings: Resignations fell by 28%."])

    def test_a_lost_source_is_sent_back_with_the_findings(self):
        client = ScriptedClient(demo.SCRIPT)
        research = collect(client, demo.BRIEFS)
        drafts = synthesise(client, demo.QUESTION, research.findings, INSTRUCTIONS, STATEMENTS_SCHEMA, citation_problems)
        self.assertEqual((len(research.rejected), len(drafts), drafts[-1][1]), (1, 2, []))
        second_brief = client.requests[-1]["messages"][0]["content"]
        self.assertIn("F3 is not used in any statement", second_brief)
        self.assertIn("mentoring-review.pdf", second_brief)

    def test_a_subagent_that_fails_costs_only_its_own_findings(self):
        research = collect(ScriptedClient([reply("refusal"), *demo.SCRIPT[2:]]), demo.BRIEFS)
        self.assertEqual((len(research.findings), [e["agent"] for e in research.failed]), (2, ["web-search"]))

    def test_the_citation_comes_from_the_metadata(self):
        self.assertEqual(cite(SURVEY), "council-staff-survey.pdf, 2025-01-20")


if __name__ == "__main__":
    unittest.main()
