"""C6.4: results are matched by custom_id, the cause decides what is sent again, and no claim gets lost."""

import unittest
from types import SimpleNamespace

from backend import store
from claims.reader import Claim, read_inbox, read_labels
from claude_env import reply, text, tool_use
from demo.pretend_api import FAULTS, pretend
from extraction.request import FIELDS, FIRMER, MAX_TOKENS, MOST_TOKENS, for_claim
from recovery.next_step import next_requests, read_result
from recovery.parts import MAX_PART_CHARS, join, split
from routing.day import MAX_ROUNDS, run_day
from routing.router import NOW
from sending.send import check_ids

INBOX, LABELS = {claim.claim_id: claim for claim in read_inbox()}, read_labels()
LONG, SHORT, SCAN = INBOX["CLM-4103"], INBOX["CLM-4101"], INBOX["CLM-4104"]


def answered(stop_reason: str, *blocks):
    return SimpleNamespace(type="succeeded", message=reply(stop_reason, *blocks))


def errored(kind: str, message: str = "some words"):
    return SimpleNamespace(type="errored", error=SimpleNamespace(error=SimpleNamespace(type=kind, message=message)))


def after(result, claim: Claim = SHORT, params: dict | None = None):
    """What is sent instead of a claim's request when this result came back."""
    return next_requests(claim.claim_id, params or for_claim(claim), read_result(result), claim)[1]


def backlog(*claims: Claim, faults=None, script=None):
    """These claims in a batch. `script` can replace the pretend API's answer to a custom_id."""
    client, clock = pretend(faults)
    api = client.messages.batches
    usual = api.result
    api.result = lambda custom_id, params: (script or {}).get(custom_id) or usual(custom_id, params)
    run_day(client, list(claims), clock)
    return [[request["custom_id"] for request in batch] for batch in api.batches], api


class MatchingTest(unittest.TestCase):
    def test_results_in_another_order_reach_their_claim(self):
        claims = [claim for claim in INBOX.values() if claim.group == "backlog" and claim.text]
        _, api = backlog(*claims)
        came_back = [entry.custom_id for entry in api.results("batch-1")]
        self.assertNotEqual(came_back, [claim.claim_id for claim in claims])  # by position every claim would be wrong
        self.assertEqual(store.SAVED, {claim.claim_id: LABELS[claim.claim_id] for claim in claims})

    def test_a_result_that_never_came_is_sent_again(self):
        client, clock = pretend()
        api, usual = client.messages.batches, client.messages.batches.results
        api.results = lambda batch_id: (e for e in usual(batch_id) if batch_id != "batch-1" or e.custom_id != "CLM-4101")
        run_day(client, [SHORT, INBOX["CLM-4102"]], clock)
        self.assertEqual([[r["custom_id"] for r in batch] for batch in api.batches], [["CLM-4101", "CLM-4102"], ["CLM-4101"]])
        self.assertEqual(sorted(store.SAVED), ["CLM-4101", "CLM-4102"])

    def test_a_bad_or_doubled_id_stops_the_day_before_anything_is_sent(self):
        for ids in (["CLM/4101"], [""], [None], ["C" * 51], ["CLM-1", "CLM-1"], ["CLM-1-part1"]):
            with self.assertRaises(ValueError):
                check_ids(ids)
        client, clock = pretend()
        with self.assertRaises(ValueError):
            run_day(client, [SHORT, SHORT], clock)
        self.assertEqual((client.requests, client.messages.batches.batches), ([], []))


class CauseTest(unittest.TestCase):
    def test_nothing_was_wrong_so_the_same_request_goes_again(self):
        params = for_claim(SHORT)
        for result in (SimpleNamespace(type="expired"), errored("api_error"), errored("overloaded_error"),
                       errored("rate_limit_error"), answered("schema_enforcement_failed", tool_use("t", "extract_claim", {})), None):
            self.assertEqual(after(result, params=params), {"CLM-4101": params})

    def test_succeeded_without_a_record_is_a_failure(self):
        whole = LABELS["CLM-4101"]
        for blocks in ((), (text("Hail damage."),), (tool_use("t", "extract_claim", None),),
                       (tool_use("t", "extract_claim", {"policy_number": "PC-11872"}),)):
            result = answered("tool_use" if blocks and blocks[0].type == "tool_use" else "end_turn", *blocks)
            self.assertIsNone(read_result(result).record)
            again = after(result)["CLM-4101"]["messages"][0]["content"]
            self.assertEqual((again[:-1], again[-1]["text"]), (for_claim(SHORT)["messages"][0]["content"], FIRMER))
        self.assertEqual(read_result(answered("tool_use", tool_use("t", "extract_claim", whole))).record, whole)

    def test_a_cut_off_answer_gets_more_room_once(self):
        cut_off = answered("max_tokens", tool_use("t", "extract_claim", LABELS["CLM-4101"]))  # looks whole, but may not be
        self.assertEqual(for_claim(SHORT)["max_tokens"], MAX_TOKENS)
        more = after(cut_off)["CLM-4101"]
        self.assertEqual(more["max_tokens"], MOST_TOKENS)
        self.assertEqual(after(cut_off, params=more), {})

    def test_an_invalid_request_is_split_or_goes_to_a_person_but_never_again_as_it_was(self):
        for words in ("prompt is too long", "the words of a message can change"):
            self.assertEqual(list(after(errored("invalid_request_error", words), LONG)), [f"CLM-4103-part{n}" for n in (1, 2, 3)])
            self.assertEqual(after(errored("invalid_request_error", words), SHORT), {})
            self.assertEqual(after(errored("invalid_request_error", words), SCAN), {})

    def test_what_asking_again_cannot_help_goes_to_a_person(self):
        for result in (answered("refusal"), SimpleNamespace(type="canceled"), errored("authentication_error"), errored("a_new_error")):
            self.assertEqual(after(result, LONG), {})

    def test_an_api_error_becomes_a_result_and_a_bug_does_not(self):
        client, clock = pretend()
        run_day(client, [SCAN, SHORT], clock, choose=lambda claim: NOW)
        self.assertEqual((list(store.WITH_PERSON), list(store.SAVED)), (["CLM-4104"], ["CLM-4101"]))  # the next claim still went

        def broken(**request):
            raise TypeError("a mistake in our own code")
        client.messages.create = broken
        with self.assertRaises(TypeError):
            run_day(client, [SHORT], clock, choose=lambda claim: NOW)


class WholeClaimTest(unittest.TestCase):
    def test_the_second_batch_holds_only_the_failures(self):
        batches, _ = backlog(*(claim for claim in INBOX.values() if claim.group == "backlog"), faults=FAULTS)
        self.assertEqual(batches[1], ["CLM-4103-part1", "CLM-4103-part2", "CLM-4103-part3", "CLM-4105", "CLM-4106"])
        self.assertEqual((len(store.SAVED), list(store.WITH_PERSON)), (5, ["CLM-4104"]))

    def test_a_claim_with_a_missing_part_is_not_saved_by_half(self):
        batches, _ = backlog(LONG, script={"CLM-4103-part2": answered("refusal"), "CLM-4103-part3": SimpleNamespace(type="expired")})
        self.assertEqual(len(batches), 2)  # part 3 isn't sent again: a person has the claim already
        self.assertEqual((store.SAVED, store.WITH_PERSON), ({}, {"CLM-4103": "refusal"}))

    def test_a_part_that_expired_goes_again_alone_and_the_claim_is_whole(self):
        batches, _ = backlog(LONG, faults={"CLM-4103-part3": "expired"})
        self.assertEqual(batches[2:], [["CLM-4103-part3"]])
        self.assertEqual(store.SAVED, {"CLM-4103": LABELS["CLM-4103"]})  # saved once, when the last part was there

    def test_a_part_is_not_cut_again(self):
        batches, _ = backlog(LONG, script={"CLM-4103-part1": errored("invalid_request_error", "prompt is too long")})
        self.assertEqual((len(batches), store.SAVED, list(store.WITH_PERSON)), (2, {}, ["CLM-4103"]))

    def test_parts_that_disagree_go_to_a_person(self):
        other = answered("tool_use", tool_use("t", "extract_claim", dict.fromkeys(FIELDS) | {"amount_claimed": 12.0}))
        backlog(LONG, script={"CLM-4103-part2": other})
        self.assertEqual((store.SAVED, store.WITH_PERSON), ({}, {"CLM-4103": "its parts disagree on amount_claimed"}))

    def test_a_record_without_any_value_goes_to_a_person(self):
        backlog(SHORT, script={"CLM-4101": answered("tool_use", tool_use("t", "extract_claim", dict.fromkeys(FIELDS)))})
        self.assertEqual((store.SAVED, list(store.WITH_PERSON)), ({}, ["CLM-4101"]))

    def test_after_three_tries_a_person_gets_the_claim(self):
        batches, _ = backlog(SHORT, INBOX["CLM-4102"], script={"CLM-4101": SimpleNamespace(type="expired")})
        self.assertEqual(batches, [["CLM-4101", "CLM-4102"], ["CLM-4101"], ["CLM-4101"]])
        self.assertEqual(store.WITH_PERSON, {"CLM-4101": f"no record after {MAX_ROUNDS} tries, the last cause: expired"})
        self.assertEqual(list(store.SAVED), ["CLM-4102"])


class PartsTest(unittest.TestCase):
    def test_no_line_gets_lost_and_every_part_fits(self):
        parts = split(LONG.text)
        title, *lines = [line for line in LONG.text.splitlines() if line.strip()]
        self.assertTrue(all(len(part) <= MAX_PART_CHARS and part.startswith(title) for part in parts))
        in_parts = [line for part in parts for line in part.splitlines()[2:] if line.strip()]
        self.assertEqual(in_parts, lines)

    def test_a_document_without_any_paragraph_is_cut_too(self):
        for text_ in ("x" * 10_000, "Title\n" + "y" * 10_000, "Title\n" + "row of a table\n" * 700, "Title\n\n" + ("z" * 2_955 + "\n\n") * 3):
            parts = split(text_)
            self.assertGreater(len(parts), 1)
            self.assertTrue(all(len(part) <= MAX_PART_CHARS for part in parts))
            self.assertTrue(all(part.split("\n", 2)[2].strip() for part in parts))  # no part is only a title
        self.assertEqual(sum(part.count("x") for part in split("x" * 10_000)), 10_000)

    def test_join_takes_each_value_from_the_part_that_has_it(self):
        empty = dict.fromkeys(FIELDS)
        self.assertEqual(join([empty | {"policy_number": "PC-1"}, empty, empty | {"amount_claimed": 0}]),
                         (empty | {"policy_number": "PC-1", "amount_claimed": 0}, []))
        self.assertEqual(join([empty | {"amount_claimed": 0}, empty | {"amount_claimed": 5}])[1], ["amount_claimed"])


if __name__ == "__main__":
    unittest.main()
