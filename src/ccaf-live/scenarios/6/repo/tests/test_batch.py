"""Results are matched by custom_id, only failures are sent again, and no record skips the checks."""

import unittest

from batch.failures import failure, fixed_requests
from batch.nightly import hand_over, run_night
from claude_env import ScriptedClient, reply
from demo import batch_results as demo
from documents.reader import read_document
from downstream.ledger import Ledger
from evals.labels import LABELS, label
from extraction.extract import FIRMER, request_params
from review.calibration import calibrate, load_log
from review.routing import Router

DOCUMENTS = {doc_id: read_document(doc_id) for doc_id in demo.NIGHT}


def whole_night(rounds: list[dict]) -> tuple[ScriptedClient, Router]:
    client, router = ScriptedClient(demo.RETRIES), Router(calibrate(load_log()), Ledger())
    hand_over(client, run_night(demo.ScriptedBatches(rounds), DOCUMENTS), DOCUMENTS, router)
    return client, router


class BatchTest(unittest.TestCase):
    def test_results_in_another_order_still_reach_their_document(self):
        night = run_night(demo.ScriptedBatches(demo.SCRIPT), DOCUMENTS)
        self.assertCountEqual(night.records, demo.NIGHT)
        for doc_id in set(demo.NIGHT) - {"FP-118"}:  # that one comes back with a wrong total
            self.assertEqual(night.records[doc_id], LABELS[doc_id] | {"confidence": demo.SURE})

    def test_the_second_batch_holds_only_the_failures(self):
        night = run_night(demo.ScriptedBatches(demo.SCRIPT), DOCUMENTS)
        self.assertEqual(night.sent, 6 + 4)

    def test_a_cut_off_reply_is_a_failure_and_gets_more_room(self):
        self.assertEqual(failure(demo.succeeded(stop_reason="max_tokens")), "max_tokens")
        again = fixed_requests("TW-1128", "max_tokens", request_params("x", max_tokens=100), "x")
        self.assertEqual(again["TW-1128"]["max_tokens"], 200)

    def test_a_text_reply_is_sent_again_with_the_firmer_instruction(self):  # as in extraction/extract.py
        self.assertEqual(failure(demo.succeeded(stop_reason="end_turn")), "no tool call")
        again = fixed_requests("KB-2041", "no tool call", request_params("x"), "x")
        self.assertEqual(again["KB-2041"]["messages"][0]["content"], f"x\n{FIRMER}")

    def test_a_document_longer_than_the_context_window_is_split(self):
        why = failure(demo.errored("invalid_request_error", "prompt is too long"))
        again = fixed_requests("MS-900", why, request_params("x"), DOCUMENTS["MS-900"])
        self.assertEqual(list(again), ["MS-900-p1", "MS-900-p2"])

    def test_a_refusal_is_not_sent_again(self):
        self.assertEqual(fixed_requests("KB-2041", failure(demo.succeeded(stop_reason="refusal")), {}, ""), {})

    def test_a_nights_records_are_checked_retried_and_routed_before_they_are_posted(self):
        client, router = whole_night(demo.SCRIPT)
        posted = {number: entry["total"] for (_, number), entry in router.ledger.entries.items()}
        self.assertEqual(posted, {"KB-2041": 174.6, "FP-118": 108.0, "MS-900": 636.0})
        self.assertEqual(len(client.requests), 1)  # one retry, for the wrong total of FP-118
        self.assertEqual([item["doc_id"] for item in router.queue], ["GS-77", "HH-005518", "TW-1128"])

    def test_a_split_document_that_does_not_add_up_goes_to_a_person_without_a_retry(self):
        second = demo.SCRIPT[1] | {"MS-900-p2": demo.succeeded(label("MS-900", lines=[]))}
        client, router = whole_night([demo.SCRIPT[0], second])
        self.assertIn("total: lines + tax = 436.00, but total is 636.00", router.queue[-1]["reasons"])
        self.assertFalse([r for r in client.requests if DOCUMENTS["MS-900"] in r["messages"][0]["content"]])

    def test_a_split_document_with_a_missing_page_goes_to_a_person(self):
        second = demo.SCRIPT[1] | {"MS-900-p2": demo.succeeded(stop_reason="refusal")}
        _, router = whole_night([demo.SCRIPT[0], second])
        self.assertEqual(router.queue[-1]["reasons"], ["no record (a page is missing)"])

    def test_what_still_fails_after_the_last_batch_goes_to_a_person(self):
        _, router = whole_night([{doc_id: demo.expired() for doc_id in demo.NIGHT}] * 3)
        self.assertEqual([item["doc_id"] for item in router.queue], list(demo.NIGHT))
        self.assertEqual(router.queue[0]["reasons"], ["no record (still failing after 3 batches)"])


if __name__ == "__main__":
    unittest.main()
