"""The flexible schema rejects no valid claim, and what it lets through is what a person read in the form."""

import unittest

from claude_env import ScriptedClient, reply, text, tool_use
from demo.scripted_claims import FLEXIBLE, FLEXIBLE_FIELDS, RIGID
from documents.reader import read_claims, read_labels
from extraction.extract import FIRMER, REJECTED, RIGHT, WRONG, NoRecord, extract, outcome, try_rigid
from prompts.load import load
from schemas.claim_tool import FLEXIBLE_TOOL, may_be_null, schema_errors
from validation.routing import NOTE, PROCESS, REVIEW, route

CLAIMS, LABELS = read_claims(), read_labels()


def checked(**changes) -> dict:
    """{claim id: Routed} for the eight scripted replies; `changes` go into every record."""
    client = ScriptedClient(FLEXIBLE)
    return {claim_id: route(extract(client, form, FLEXIBLE_TOOL, load("flexible")) | changes, form) for claim_id, form in CLAIMS.items()}


class SchemaTest(unittest.TestCase):
    def test_the_rigid_schema_rejects_valid_claims_and_lets_guesses_through(self):
        client, results = ScriptedClient(RIGID), []
        for claim_id, form in CLAIMS.items():
            record, errors = try_rigid(client, form, load("rigid"))
            results.append(outcome(record["claimDate"], LABELS[claim_id], REJECTED if errors else ""))
        self.assertEqual([results.count(x) for x in (REJECTED, WRONG, RIGHT)], [5, 2, 1])

    def test_the_flexible_schema_accepts_every_true_record(self):
        for claim_id, routed in checked().items():
            self.assertEqual(schema_errors(FLEXIBLE_TOOL, routed.record), [], claim_id)  # after the checks too
            self.assertEqual(routed.record["claimDateNormalized"], LABELS[claim_id], claim_id)

    def test_only_the_claim_id_needs_a_value_and_every_key_is_there(self):
        schema = FLEXIBLE_TOOL["input_schema"]
        self.assertEqual(set(schema["properties"]) - set(may_be_null(FLEXIBLE_TOOL)), {"claimId"})
        self.assertEqual(schema["required"], list(schema["properties"]))  # a gap is a null, never a missing key
        self.assertTrue(FLEXIBLE_TOOL["strict"])
        self.assertFalse(schema["additionalProperties"])


class RoutingTest(unittest.TestCase):
    def test_the_three_routes(self):
        routes = {claim_id: r.route for claim_id, r in checked().items()}
        self.assertEqual([c for c in routes if routes[c] == PROCESS], ["CLM-1001", "CLM-2001", "CLM-2003"])
        self.assertEqual([c for c in routes if routes[c] == NOTE], ["CLM-2004", "CLM-3001"])
        self.assertEqual([c for c in routes if routes[c] == REVIEW], ["CLM-1002", "CLM-2002", "CLM-3002"])

    def test_a_guess_becomes_null_and_unclear_with_a_reason(self):
        routed = checked()["CLM-3002"]
        self.assertEqual(routed.dropped, "2024-05-06")  # what the scripted Claude gave, "certain"
        record = routed.record
        self.assertEqual((record["claimDateRaw"], record["claimDateNormalized"], record["dateConfidence"]), ("05/06/2024", None, "unclear"))
        self.assertIn("2024-05-06 or 2024-06-05", record["dateNote"])

    def test_a_value_that_is_not_in_the_form_goes_to_a_person(self):
        for change in ({"claimId": "CLM-100"}, {"policyNumber": "PN-00000"}, {"claimAmount": 99.0}, {"currencyCode": "CHF"}):
            self.assertEqual({r.route for r in checked(**change).values()}, {REVIEW}, change)

    def test_a_broken_record_goes_to_a_person_without_a_date(self):
        good = dict(zip(FLEXIBLE_FIELDS, FLEXIBLE[0].content[0].input.values()))
        no_key = {k: v for k, v in good.items() if k != "claimDateRaw"}
        for record in ({}, no_key, good | {"claimId": None}, good | {"claimDateRaw": 20240115}, good | {"dateConfidence": "sure"}):
            routed = route(record, CLAIMS["CLM-1001"])
            self.assertEqual((routed.route, routed.record["claimDateNormalized"]), (REVIEW, None), record)

    def test_the_check_cannot_tell_which_date_on_the_form_it_is(self):
        # A known limit: the incident date is printed and has one reading. Labelled forms show this mistake, code can't.
        wrong = FLEXIBLE[1].content[0].input | {"claimDateRaw": "2024-02-02", "claimDateNormalized": "2024-02-02", "dateConfidence": "certain"}
        routed = route(wrong, CLAIMS["CLM-1002"])
        self.assertEqual(routed.route, PROCESS)
        self.assertEqual(outcome(routed.record["claimDateNormalized"], LABELS["CLM-1002"]), WRONG)


class ExtractTest(unittest.TestCase):
    def test_a_text_answer_is_asked_again_and_a_refusal_is_not(self):
        client = ScriptedClient([reply("end_turn", text("This is a claim form.")), FLEXIBLE[0]])
        self.assertEqual(extract(client, "a form", FLEXIBLE_TOOL, "")["claimId"], "CLM-1001")
        self.assertIn(FIRMER, client.requests[1]["messages"][0]["content"])
        for stop in ("refusal", "max_tokens"):
            client = ScriptedClient([reply(stop, tool_use("t1", "extract_claim", {"claimId": "CLM-1"})), FLEXIBLE[0]])
            with self.assertRaises(NoRecord):
                extract(client, "a form", FLEXIBLE_TOOL, "")
            self.assertEqual(len(client.requests), 1)

    def test_the_comments_in_the_prompts_never_reach_claude(self):
        for name in ("rigid", "flexible"):
            self.assertNotIn("<!--", load(name))
            self.assertNotIn("extraction/extract.py sends it", load(name))
        self.assertIn("| The form prints |", load("flexible"))


if __name__ == "__main__":
    unittest.main()
