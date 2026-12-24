"""C6.4: who waits decides the path, and the deadline decides whether a second batch fits."""

import unittest
from datetime import datetime, timedelta

from backend import store
from claims.reader import Claim, read_inbox, read_labels
from demo.pretend_api import CALL_SECONDS, FAULTS, pretend
from routing.costs import CLAIMS_A_DAY, SAME_DAY, cost_a_day, plans
from routing.day import run_day
from routing.router import BATCH, NOW, path_again, path_for

INBOX, LABELS = read_inbox(), read_labels()
SAME_DAY_IDS = [claim.claim_id for claim in INBOX if claim.group == "same-day"]


def day(faults=None, **more):
    """One morning on the pretend API. Returns its client and the ids that went into each batch."""
    client, clock = pretend(faults, **more)
    start = clock.now()
    run_day(client, INBOX, clock)
    return client, [[request["custom_id"] for request in batch] for batch in client.messages.batches.batches], start


class PathTest(unittest.TestCase):
    def test_only_the_backlog_goes_into_a_batch(self):
        self.assertEqual(path_for(Claim("CLM-1", "backlog")), BATCH)
        self.assertEqual(path_for(Claim("CLM-1", "same-day")), NOW)

    def test_a_group_we_do_not_know_goes_now(self):
        for group in ("", None, "Backlog?", "urgent"):  # a wrong "now" costs half a cent, a wrong "batch" somebody's day
            self.assertEqual(path_for(Claim("CLM-1", group)), NOW)

    def test_no_same_day_claim_is_ever_in_a_batch(self):
        _, batches, start = day(FAULTS)
        self.assertFalse(set(SAME_DAY_IDS) & {custom_id for batch in batches for custom_id in batch})
        ready = [(store.READY[i] - start).total_seconds() for i in SAME_DAY_IDS]
        self.assertEqual(ready, [CALL_SECONDS, 2 * CALL_SECONDS, 3 * CALL_SECONDS])  # each one is saved as soon as it is back

    def test_both_apis_get_the_same_request(self):
        client, clock = pretend()
        run_day(client, INBOX, clock, choose=lambda claim: NOW)
        now = client.requests[0]
        client, clock = pretend()
        run_day(client, INBOX, clock, choose=lambda claim: BATCH)
        self.assertEqual(client.messages.batches.batches[0][0], {"custom_id": INBOX[0].claim_id, "params": now})


class CostTest(unittest.TestCase):
    def test_the_costs_of_the_case_study(self):
        self.assertAlmostEqual(cost_a_day(0), 500)
        self.assertAlmostEqual(cost_a_day(CLAIMS_A_DAY), 250)
        self.assertAlmostEqual(plans()[-1][1], (SAME_DAY * 1 + (CLAIMS_A_DAY - SAME_DAY) * 0.5) / 100)  # in dollars
        for wrong in (-1, CLAIMS_A_DAY + 1):
            with self.assertRaises(ValueError):
                cost_a_day(wrong)

    def test_only_answered_requests_are_paid_for(self):
        day(FAULTS)
        self.assertEqual(store.BILLED, {NOW: 3, BATCH: 3 + 5})  # not the expired one, nor the two that were refused


class DeadlineTest(unittest.TestCase):
    def test_a_second_batch_needs_24_hours(self):
        now = datetime(2026, 3, 9, 9, 0)
        self.assertEqual(path_again(BATCH, now, now + timedelta(hours=24)), BATCH)
        self.assertEqual(path_again(BATCH, now, now + timedelta(hours=23, minutes=59)), NOW)
        self.assertEqual(path_again(NOW, now, now + timedelta(hours=90)), NOW)  # a reviewer waits, however much time is left

    def test_after_a_slow_batch_the_failures_go_now(self):
        _, batches, _ = day(FAULTS, minutes=9 * 60)  # it ends at 16:00, 17 hours before the report is read
        self.assertEqual(len(batches), 1)
        self.assertEqual(store.BILLED, {NOW: 3 + 5, BATCH: 3})
        self.assertEqual(store.SAVED, {i: LABELS[i] for i in store.SAVED})
        self.assertEqual(len(store.SAVED), 8)

    def test_a_batch_that_expired_as_a_whole_still_makes_the_report(self):
        backlog = {claim.claim_id: "expired" for claim in INBOX if claim.group == "backlog"}
        _, _, start = day(backlog, minutes=24 * 60)
        self.assertEqual(len(store.SAVED), 8)
        self.assertLess(max(store.READY.values()) - start, timedelta(hours=26))


if __name__ == "__main__":
    unittest.main()
