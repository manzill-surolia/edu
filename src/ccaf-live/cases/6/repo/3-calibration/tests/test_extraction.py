"""The examples go to Claude and are no labelled claims, and every doubt about a record leads to a person."""

import json
import unittest

from calibration.accuracy import score, wrong_fields
from calibration.sample import stratified
from calibration.thresholds import thresholds
from claims.month import automated
from claims.reader import read_labelled, read_vehicle_texts
from claude_env import ScriptedClient, reply, text
from demo.scripted_claude import scripted_claude
from extraction.extract import extract, extract_again
from extraction.prompt import EXAMPLES, system_prompt
from extraction.schema import FIELDS, FLAGS, VEHICLE
from review.routing import AUTOMATIC, DETAILED, ROUTINE, route

LABELLED = read_labelled(stratified(automated()))
VEHICLE_CLAIMS, TEXTS = LABELLED["vehicle"], read_vehicle_texts()
LIMITS = {"vehicle": 0.94, "property": None}
GOOD = {"claimAmount": 900, "dateOfLoss": "2024-03-01", "vehicleMake": "Kia", "vehicleModel": "Rio",
        "confidence": dict.fromkeys(FIELDS["vehicle"], 0.97), "flags": []}


def again(examples: list[dict]):
    client = ScriptedClient([scripted_claude] * len(VEHICLE_CLAIMS))
    return extract_again(client, VEHICLE_CLAIMS, TEXTS, system_prompt(examples)), client


class PromptTest(unittest.TestCase):
    def test_no_example_is_a_labelled_claim(self):
        models = {claim.truth["vehicleModel"] for claim in VEHICLE_CLAIMS}
        for example in EXAMPLES:
            self.assertNotIn(example["claim"], TEXTS.values())
            self.assertNotIn(example["answer"]["vehicleModel"], models)

    def test_the_examples_show_when_a_field_is_null_and_give_a_reason(self):
        self.assertEqual([[n for n in FIELDS["vehicle"] if e["answer"][n] is None] for e in EXAMPLES],
                         [[], ["claimAmount", "dateOfLoss"], ["dateOfLoss"], []])  # a plain claim is one of them
        for example in EXAMPLES:
            self.assertTrue(example["why"])
            self.assertEqual(list(example["answer"]), VEHICLE["required"])  # the shape that the schema asks for
            self.assertLessEqual(set(example["answer"]["flags"]), set(FLAGS))
            for name in FIELDS["vehicle"]:  # a value is sure, a null is not
                self.assertEqual(example["answer"]["confidence"][name] < 0.5, example["answer"][name] is None)

    def test_every_field_has_a_confidence_and_none_may_be_left_out(self):
        self.assertEqual(VEHICLE["properties"]["confidence"]["required"], list(FIELDS["vehicle"]))
        self.assertEqual(VEHICLE["required"], list(VEHICLE["properties"]))


class ExtractTest(unittest.TestCase):
    def test_all_labelled_claims_are_sent_again_and_only_the_prompt_differs(self):
        (old, plain), (new, helped) = again([]), again(EXAMPLES)
        self.assertEqual(len(helped.requests), 50)
        self.assertEqual([r["messages"] for r in plain.requests], [r["messages"] for r in helped.requests])
        self.assertEqual(len({r["system"] for r in helped.requests}), 1)
        for example in EXAMPLES:
            self.assertIn(example["claim"], helped.requests[0]["system"])
        self.assertEqual((score(old).right, score(new).right), (39, 48))  # scripted: what the code counts, not what Claude does

    def test_only_a_reply_that_ended_normally_holds_a_record(self):
        good = reply("end_turn", text(json.dumps(GOOD)))
        for first in (reply("end_turn"), reply("end_turn", text("")), reply("schema_enforcement_failed", text('{"claimAmount": 900'))):
            self.assertEqual(extract(ScriptedClient([first, good]), "a claim", ""), GOOD)  # asked once more
        for stop in ("refusal", "max_tokens"):
            client = ScriptedClient([reply(stop, text(json.dumps(GOOD))), good])
            self.assertEqual(extract(client, "a claim", ""), {})
            self.assertEqual(len(client.requests), 1)


class RouteTest(unittest.TestCase):
    def way(self, claim_type="vehicle", limits=LIMITS, **changes) -> str:
        return route(claim_type, GOOD | changes, limits)[0]

    def sure(self, **changes) -> dict:
        return {"confidence": GOOD["confidence"] | changes}

    def test_the_three_ways(self):
        self.assertEqual(self.way(), AUTOMATIC)
        self.assertEqual(self.way(**self.sure(claimAmount=0.93)), ROUTINE)
        self.assertEqual(self.way(**self.sure(claimAmount=0.79)), DETAILED)

    def test_a_null_goes_to_a_person_however_sure_claude_is(self):
        for gap in (None, "", "  "):
            self.assertEqual(self.way(dateOfLoss=gap), DETAILED)
        self.assertEqual(route("vehicle", {}, LIMITS), (DETAILED, "no record"))

    def test_a_type_without_a_threshold_is_never_automatic(self):
        self.assertEqual(self.way(limits={}), ROUTINE)
        self.assertEqual(self.way(limits={"vehicle": None}), ROUTINE)
        self.assertEqual(self.way("travel"), DETAILED)  # a type nobody has measured

    def test_a_flag_or_a_broken_confidence_is_a_doubt(self):
        self.assertEqual(self.way(flags=["amount_is_range"]), ROUTINE)
        for wrong in (97, True, "0.99", None):
            self.assertEqual(self.way(**self.sure(claimAmount=wrong)), DETAILED)

    def test_fewer_wrong_claims_go_on_without_a_person(self):
        new = LABELLED | {"vehicle": again(EXAMPLES)[0]}
        limits = thresholds(new)
        wrong = []
        # Each claim that route() sends on automatically although wrong_fields() finds a mistake in it.
        for claims in new.values():
            for c in claims:
                if route(c.claim_type, c.record, limits)[0] == AUTOMATIC and wrong_fields(c):
                    wrong.append(c.claim_id)
        self.assertEqual(wrong, ["MED-2025"])  # before, 14 wrong claims went on: 1 medical, 2 property, 11 vehicle


if __name__ == "__main__":
    unittest.main()
