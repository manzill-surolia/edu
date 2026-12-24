"""C5.3 · The batch: sent only after the sample passed, one request for each pull request, results found by custom_id."""

import re
import unittest
from pathlib import Path
from types import SimpleNamespace as Entry

import ci.batch
from ci.batch import batch_requests, collect, cost, submit
from demo.stand_in import stand_in
from refine.loop import refine
from refine.request import request_for
from refine.standards import BEFORE, standards
from tests.helpers import PULLS, REFUNDS, REPORTS, SAMPLE, always, answer, with_batches

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"
quiet = lambda line: None


def result(pull, kind="succeeded", **more):
    return Entry(custom_id=f"pr-{pull.number}", result=Entry(type=kind, **more))


class Batch(unittest.TestCase):
    def test_every_request_has_its_own_valid_id(self):
        ids = [request["custom_id"] for request in batch_requests(PULLS, standards())]
        self.assertEqual(len(set(ids)), 200)
        self.assertTrue(all(re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", one) for one in ids))

    def test_nothing_is_sent_when_the_sample_fails(self):
        client = with_batches(always(stand_in))
        self.assertIsNone(submit(client, PULLS, BEFORE, [], quiet))
        self.assertEqual(client.sent, [])

    def test_the_batch_is_sent_with_the_text_that_passed(self):
        client = with_batches(always(stand_in))
        self.assertEqual(submit(client, PULLS, standards(), [], quiet), "msgbatch_1")
        self.assertEqual(client.sent, [batch_requests(PULLS, standards())])

    def test_only_the_failed_ones_go_again(self):
        client = with_batches(always(stand_in))
        submit(client, PULLS, standards(), [1041, 1200], quiet)
        self.assertEqual([request["custom_id"] for request in client.sent[0]], ["pr-1041", "pr-1200"])
        with self.assertRaises(SystemExit):
            submit(client, PULLS, standards(), [999], quiet)

    def test_results_come_in_any_order_and_are_checked(self):
        fine = stand_in(**request_for(REPORTS, standards()))
        first, second, third, fourth, fifth = PULLS[:5]
        entries = [result(fifth, "expired"), result(second, message=answer("x", "max_tokens")), result(REPORTS, message=fine),
                   result(third, message=stand_in(**request_for(third, BEFORE))), result(REFUNDS, message=fine),
                   result(fourth, "errored", error=Entry(error=Entry(message="too long")))]
        files, wrong = collect(with_batches(always(None), entries), "msgbatch_1", PULLS)
        self.assertEqual(list(files), [REPORTS.number])
        self.assertEqual(sorted(wrong), sorted([second.number, third.number, fourth.number, fifth.number, REFUNDS.number]))
        self.assertEqual((wrong[fifth.number], wrong[fourth.number]), ("expired", "errored: too long"))
        with self.assertRaises(SystemExit):
            collect(with_batches(always(None), [Entry(custom_id="other", result=None)]), "msgbatch_1", PULLS)
        self.assertNotIn(first.number, wrong)

    def test_the_cost_is_counted_from_the_rounds(self):
        text = cost(refine(always(stand_in), SAMPLE).rounds, 200)
        self.assertIn("30 + 200 = 230", text)
        self.assertIn("200 + 200 + 80 = 480", text)
        self.assertIn("10 + 200 = 210", cost([{pull.number: [] for pull in SAMPLE}], 200))  # right at once: the sample is extra

    def test_the_jobs_call_commands_that_exist(self):
        commands = {word for file in WORKFLOWS.glob("*.yml") for word in re.findall(r"run: python -m ci\.batch (\w+)", file.read_text(encoding="utf-8"))}
        self.assertEqual(commands, {"sample", "submit", "collect"})
        self.assertEqual(commands, set(re.findall(r"python -m ci\.batch (\w+)", ci.batch.__doc__)))


if __name__ == "__main__":
    unittest.main()
