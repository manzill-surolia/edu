"""E3.5: thresholds come from labels, and a segment without a safe one always goes to a person."""

import unittest

from claude_env import ScriptedClient, reply
from demo.review_replies import replies
from papers.corpus import KINDS, make_corpus
from review.accuracy import accuracy, by_segment, read_values
from review.routing import MIN_LABELS, audit_sample, route, set_thresholds, threshold
from schemas.with_confidence import SCORED, SCORED_TOOL


def rows(*scores: tuple[float, bool]) -> list[dict]:
    return [{"kind": "narrative", "field": "sample_size", "confidence": c, "right": ok} for c, ok in scores]


class RoutingTest(unittest.TestCase):
    def test_the_tool_asks_for_a_score_per_field(self):
        confidence = SCORED_TOOL["input_schema"]["properties"]["confidence"]
        self.assertEqual(confidence["required"], list(SCORED))
        self.assertIn("confidence", SCORED_TOOL["input_schema"]["required"])

    def test_the_threshold_is_the_lowest_score_that_is_right_often_enough(self):
        self.assertEqual(threshold(rows((0.5, False), *[(0.9, True)] * 5, *[(0.95, True)] * 5)), 0.9)

    def test_confidently_wrong_means_no_threshold(self):
        self.assertIsNone(threshold(rows(*[(0.98, False)] * 4, *[(0.98, True)] * 6)))

    def test_a_few_right_labels_prove_nothing(self):
        self.assertIsNone(threshold(rows(*[(0.99, True)] * (MIN_LABELS - 1))))

    def test_a_good_average_hides_the_weak_segment(self):
        papers = make_corpus(40)
        papers = [p for i, p in enumerate(papers) if i != 7]  # not the oversized one
        found = read_values(ScriptedClient(replies(papers, often=6)), papers)
        self.assertGreater(accuracy(found), 0.9)
        self.assertLess(by_segment(found)["narrative", "sample_size"], 0.5)
        limits = set_thresholds(found)
        accepted, queue = route(found, limits)
        self.assertIsNone(limits["narrative", "sample_size"])
        self.assertEqual(sum(r["kind"] == "narrative" and r["field"] == "sample_size" for r in queue), 10)
        self.assertEqual(accuracy(accepted), 1.0)

    def test_the_sample_has_values_of_every_segment(self):
        found = [{"kind": k, "field": f, "right": True} for k in KINDS for f in SCORED for _ in range(5)]
        sampled = {(r["kind"], r["field"]) for r in audit_sample(found)}
        self.assertEqual(sampled, {(k, f) for k in KINDS for f in SCORED})

    def test_a_paper_without_a_record_goes_to_a_person(self):
        paper = make_corpus(1)
        limits = {(paper[0]["kind"], f): 0.9 for f in SCORED}
        accepted, queue = route(read_values(ScriptedClient([reply("refusal")]), paper), limits)
        self.assertEqual((accepted, len(queue)), ([], len(SCORED)))


if __name__ == "__main__":
    unittest.main()
