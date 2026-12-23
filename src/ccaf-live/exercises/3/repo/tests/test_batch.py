"""E3.4: results go by custom_id, only failures go again, and the deadline picks the route."""

import unittest
from contextlib import nullcontext
from datetime import timedelta
from types import SimpleNamespace

from batch.deadline import BATCH_LIMIT, SLA_HOURS, WORST_CASE, retry_route
from batch.failures import MAX_CHARS, merge, next_step, split
from batch.pipeline import process
from claude_env import reply
from demo.batch_replies import ScriptedBatches
from extraction.few_shot import with_examples
from papers.corpus import OVERSIZED, make_corpus
from papers.library import EXAMPLES

PAPERS = make_corpus()


def outcome(kind: str, **more):
    return SimpleNamespace(type=kind, **more)


class BatchTest(unittest.TestCase):
    def setUp(self):
        self.batches = ScriptedBatches(PAPERS)
        self.client = SimpleNamespace(messages=SimpleNamespace(batches=self.batches))

    def test_every_paper_gets_its_own_record_although_results_arrive_in_another_order(self):
        done = process(self.client, PAPERS)
        self.assertEqual(done.records, {p["id"]: p["gold"] for p in PAPERS})
        self.assertEqual(done.review, [])

    def test_no_two_papers_share_a_title(self):  # or a result under the wrong paper would go unnoticed
        titles = {p["gold"]["title"] for p in PAPERS}
        self.assertEqual(len(titles), len(PAPERS))
        self.assertFalse(titles & {e["gold"]["title"] for e in EXAMPLES})

    def test_every_request_has_the_few_shot_examples(self):
        process(self.client, PAPERS)
        for request in self.batches.batches[0] + self.batches.batches[1]:
            self.assertEqual(request["params"]["system"], with_examples())

    def test_a_record_that_breaks_a_rule_goes_to_a_person(self):
        self.batches.gold["paper-000"] = {**PAPERS[0]["gold"], "sample_size": None}  # a trial without a sample size
        done = process(self.client, PAPERS)
        self.assertNotIn("paper-000", done.records)
        self.assertEqual(done.review, ["paper-000"])

    def test_only_failures_go_again_and_long_papers_go_in_parts(self):
        done = process(self.client, PAPERS)
        self.assertEqual(sorted(done.sent[1]), ["paper-007_part1", "paper-007_part2", "paper-021", "paper-033",
                                                "paper-058_part1", "paper-058_part2", "paper-064"])
        room = {r["custom_id"]: r["params"]["max_tokens"] for r in self.batches.batches[1]}
        self.assertEqual(room["paper-033"], 2 * room["paper-021"])  # the answer was cut off, so it gets more room

    def test_each_part_is_short_enough_and_starts_with_the_title(self):
        paper = PAPERS[OVERSIZED[0]]["text"]
        for part in split(paper):
            self.assertLessEqual(len(part), MAX_CHARS)
            self.assertEqual(part.splitlines()[0], paper.splitlines()[0])

    def test_the_detail_of_another_part_does_not_describe_this_type(self):
        first, second = PAPERS[0]["gold"], {**PAPERS[0]["gold"], "study_type": "other", "study_type_detail": "raw data"}
        self.assertIsNone(merge([first, second])["study_type_detail"])

    def test_each_kind_of_failure_gets_its_own_answer(self):
        invalid = outcome("errored", error=SimpleNamespace(error=SimpleNamespace(type="invalid_request_error")))
        self.assertEqual(next_step(invalid, "x" * (MAX_CHARS + 1)), "split")
        self.assertEqual(next_step(invalid, "short"), "review")  # it would fail the same way every time
        self.assertEqual(next_step(outcome("expired"), "short"), "same again")
        self.assertEqual(next_step(outcome("succeeded", message=reply("refusal")), "short"), "review")

    def test_a_slow_batch_sends_the_retries_through_the_messages_api(self):
        waiting = ["paper-007_part1", "paper-007_part2", "paper-021", "paper-033", "paper-058_part1", "paper-058_part2",
                   "paper-064"]
        fast, ids = self.batches.retrieve, iter(waiting)

        def slow(batch_id):
            batch = fast(batch_id)
            batch.ended_at = batch.created_at + timedelta(hours=20)
            return batch

        def stream(**params):  # the Messages API gives the same answers a second batch would
            message = self.batches.answer(2, next(ids), params).message
            return nullcontext(SimpleNamespace(get_final_message=lambda: message))

        self.batches.retrieve, self.client.messages.stream = slow, stream
        done = process(self.client, PAPERS)
        self.assertEqual(len(self.batches.batches), 1)
        self.assertEqual(done.sent[1], waiting)
        self.assertEqual(done.records, {p["id"]: p["gold"] for p in PAPERS})

    def test_the_worst_case_fits_the_sla(self):
        self.assertLess(WORST_CASE, SLA_HOURS)
        self.assertEqual((retry_route(BATCH_LIMIT), retry_route(BATCH_LIMIT - 0.1)), ("batch", "messages"))


if __name__ == "__main__":
    unittest.main()
