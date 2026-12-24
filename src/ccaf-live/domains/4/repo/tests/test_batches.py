"""What can wait goes in a batch, each result finds its document by name, and only what failed goes out again."""

import unittest
from datetime import timedelta
from types import SimpleNamespace

from backend import store
from backend.invoices import INVOICES, pages_of
from backend.workloads import MONTH, Work
from batches import old_desk
from batches.batch_desk import CHANGE, MAX_ROUNDS, PROMISE, TODAY, run_night
from batches.failures import MORE_ROOM, instead, read_result
from batches.pages import document_request, join, page_requests
from batches.plan import BATCH, NOW, REPAIR, cost, every, for_repairs, slack, way
from batches.sample import SAMPLE, TOMORROW, full_batch, passed, try_on_sample
from batches.send import ONE_TRY, api_error, check_names, review_now, run_batch
from claude_env import reply, text, tool_use
from demo.batch_day import PAGES, WHOLE, BatchAPI, CallError, answer, errored
from examples.example_desk import wrong_fields
from extraction.record_desk import for_pay_list
from extraction.request import ASK_AGAIN, SYSTEM
from extraction.tools import misfits
from validation.retry import Checked
from validation.tools import PAPER

HOURS = lambda n: timedelta(hours=n)
NO_SLEEP = lambda seconds: None


def night(documents=TODAY, needed_in=HOURS(26), api=None, **options):
    """One night on an empty desk. Returns (the night, the stand-in, the lines of the log)."""
    store.reset()
    api, log = api or BatchAPI(**options), []
    return run_night(api, list(documents), needed_in, NO_SLEEP, log.append), api, log


def sent(api):
    """The custom_ids of every batch."""
    return [[request["custom_id"] for request in batch] for batch in api.batches]


class Outcomes(BatchAPI):
    """A stand-in that gives these results, by custom_id, one after the other. Then it answers as usual."""

    def __init__(self, outcomes, **options):
        super().__init__(**options)
        self.outcomes = {custom_id: list(results) for custom_id, results in outcomes.items()}

    def _create_batch(self, requests):
        batch = super()._create_batch(requests)
        for entry in self._ended[batch.id]:
            if self.outcomes.get(entry.custom_id):
                entry.result = self.outcomes[entry.custom_id].pop(0)
        return batch


def ended(stop_reason, *blocks):
    return SimpleNamespace(type="succeeded", message=reply(stop_reason, *blocks))


class PlanTest(unittest.TestCase):
    def test_what_someone_waits_for_goes_now(self):
        self.assertEqual([way(w.needed_in, w.own_tools) for w in MONTH], [NOW, NOW, NOW, BATCH, BATCH])
        for hours, go in ((0, NOW), (23.9, NOW), (24, NOW), (24.9, NOW), (25, BATCH), (200, BATCH)):  # 24 leaves no time for a repair
            self.assertEqual(way(HOURS(hours)), go, hours)
        self.assertEqual(way(HOURS(200), own_tools=True), NOW)

    def test_a_batch_costs_half(self):
        work = Work("x", HOURS(48), False, 1000, 1000, 100)
        self.assertEqual((cost(work, NOW), cost(work, BATCH)), (6.0, 3.0))

    def test_a_batch_leaves_early_enough_for_the_full_24_hours(self):
        self.assertEqual([for_repairs(slack(HOURS(h))) for h in (18, 24, 25)],
                         ["6 hours late", "no time for what failed", "1 hour for what failed"])
        self.assertEqual([every(HOURS(h)) for h in (24, 25, 26, 30, 48, 49)], [0, 0, 1, 4, 12, 24])
        for promise in range(26, 60):  # the longest wait, a whole batch and the repair fit, whatever was promised
            self.assertGreaterEqual(HOURS(promise), HOURS(every(HOURS(promise))) + HOURS(24) + REPAIR)
        self.assertEqual(way(PROMISE - HOURS(every(PROMISE))), BATCH)


class OldDeskTest(unittest.TestCase):
    def test_by_position_a_document_gets_the_record_of_another_one(self):
        api = BatchAPI()
        old = old_desk.send_everything(api, CHANGE, TODAY)
        document, record = old_desk.swapped(old)
        self.assertNotIn(document, old_desk.in_place(old))
        self.assertEqual(misfits(PAPER["input_schema"], record), [])  # nothing about the record looks wrong
        self.assertNotEqual(wrong_fields({document: for_pay_list(record)}), [])

    def test_the_whole_batch_again_pays_twice_and_repairs_nothing_that_is_too_long(self):
        api = BatchAPI()
        old = old_desk.send_everything(api, CHANGE, TODAY)
        self.assertEqual(sent(api)[0], sent(api)[1])
        self.assertEqual((old_desk.paid_twice(old), old_desk.failed_twice(old)), (7, ["PF-9060"]))


class NightTest(unittest.TestCase):
    def test_the_night_ends_as_a_person_would_end_it(self):
        done, _, _ = night()
        paid = {d: got.record for d, got in done.read.items() if d not in ("LC-310", "HP-ST-03")}
        self.assertEqual(wrong_fields({d: for_pay_list(record) for d, record in paid.items()}), [])
        self.assertEqual(sum(r["total"] for r in store.PAY_LIST), 1250 + 133 + 40 + 930 + 630)  # HP-4417 came twice, and is paid once
        self.assertEqual([h["what"] for h in store.HANDOVERS], ["LC-310", "HP-ST-03"])

    def test_the_second_batch_holds_only_what_failed(self):
        _, api, _ = night()
        self.assertEqual(sent(api), [TODAY, ["QC-77", "NL-0912", "PF-9060-page1", "PF-9060-page2", "PF-9060-page3"]])
        self.assertEqual((api.calls, api.batches[0][0]["params"]), ([], document_request(TODAY[0])))  # the body of an ordinary call

    def test_the_order_of_the_results_does_not_matter(self):
        usual, _, _ = night()
        class Backwards(BatchAPI):
            def _results(self, name):
                return reversed(self._ended[name])
        other, _, _ = night(api=Backwards())
        self.assertEqual({d: got.record for d, got in usual.read.items()}, {d: got.record for d, got in other.read.items()})

    def test_without_time_for_a_second_batch_the_failures_go_as_calls(self):
        done, api, log = night(minutes=24 * 60)
        self.assertEqual((len(api.batches), len(api.calls), done.paid), (1, 5, {BATCH: 6, NOW: 5}))  # two errors are not billed
        self.assertIn("[6] 2 hours left: 5 ordinary calls", log)
        self.assertEqual(len(store.PAY_LIST), 5)
        _, api, _ = night(minutes=61)  # 24 hours and 59 minutes are left: no time for a repair behind the batch
        self.assertEqual(len(api.batches), 1)

    def test_the_same_night_without_any_batch(self):
        in_a_batch, _, _ = night()
        now, api, _ = night(needed_in=HOURS(3))  # an error of a call is read like one of a batch, so the pages go out here too
        self.assertEqual((api.batches, len(api.calls), now.paid), ([], 12, {NOW: 11}))
        self.assertEqual({d: got.record for d, got in now.read.items()}, {d: got.record for d, got in in_a_batch.read.items()})

    def test_a_document_without_a_result_is_not_lost(self):
        class Forgets(BatchAPI):
            def _results(self, name):
                return [entry for entry in super()._results(name) if entry.custom_id != "BF-61"]
        done, api, _ = night(["BF-61", "HP-4417-pdf"], HOURS(40), Forgets())
        self.assertEqual(sent(api), [["BF-61", "HP-4417-pdf"], ["BF-61"], ["BF-61"]])
        self.assertEqual(store.HANDOVERS, [{"what": "BF-61", "reason": f"no record after {MAX_ROUNDS} tries, no result"}])

    def test_names_that_cannot_be_a_custom_id_stop_the_night_before_it_costs_anything(self):
        for bad in ("", None, "HP 4417", "HP-4417.pdf", "x" * 60, "PF-9060-page2"):  # the last one is the name of another one's page
            with self.assertRaisesRegex(ValueError, "Nothing was sent"):
                check_names(["HP-4417-pdf", bad])
        check_names(list(INVOICES) + ["x" * 50])
        api = BatchAPI()
        with self.assertRaises(ValueError):
            run_night(api, ["PF-9060", "PF-9060-page2"], HOURS(26), NO_SLEEP)
        self.assertEqual(api.batches, [])

    def test_the_program_waits_until_the_batch_has_ended(self):
        naps, api = [], BatchAPI()
        batch, entries = run_batch(api, {"QC-77": document_request("QC-77")}, naps.append)
        self.assertEqual((len(naps), batch.processing_status, len(entries)), (1, "ended", 1))


class FailureTest(unittest.TestCase):
    def one(self, *results, document="HP-4417-pdf", **options):
        """One document whose first results are these. Returns (the requests that were sent, the reasons for a person)."""
        _, api, _ = night([document], HOURS(40), Outcomes({document: results}, **options))
        return [request["params"] for batch in api.batches for request in batch] + api.calls, [h["reason"] for h in store.HANDOVERS]

    def test_the_same_request_again_only_when_nothing_was_wrong_with_it(self):
        for kind in ("api_error", "overloaded_error", "timeout_error", "rate_limit_error", "no_answer"):
            requests, person = self.one(errored(kind, "try later"))
            self.assertEqual((len(requests), requests[0], person), (2, requests[1], []), kind)
        requests, person = self.one(SimpleNamespace(type="expired"), minutes=24 * 60)
        self.assertEqual((len(requests), requests[0], person), (2, requests[1], []))

    def test_what_another_try_cannot_repair_goes_to_a_person_at_once(self):
        for result, words in ((errored("invalid_request_error", "messages: at least one is required"), "at least one is required"),
                              (errored("permission_error", "not allowed"), "not allowed"), (errored("a_new_error", "?"), "a_new_error"),
                              (SimpleNamespace(type="canceled"), "canceled"), (ended("refusal"), "refusal")):
            requests, person = self.one(result)
            self.assertEqual((len(requests), store.PAY_LIST), (1, []), words)
            self.assertIn(words, person[0])

    def test_an_answer_that_was_cut_off_is_no_record_and_gets_more_room_once(self):
        whole = tool_use("t1", PAPER["name"], PAGES["3"])
        requests, person = self.one(ended("max_tokens", whole))
        self.assertEqual(([r["max_tokens"] for r in requests], person), ([16000, MORE_ROOM], []))
        requests, person = self.one(ended("max_tokens"), ended("max_tokens"))
        self.assertEqual((len(requests), person), (2, ["no record, max_tokens"]))

    def test_words_instead_of_a_call_are_asked_for_the_call(self):
        for said in ((text("It is an invoice."),), ()):  # an empty answer too
            requests, person = self.one(ended("end_turn", *said))
            self.assertEqual((requests[1]["messages"][-1]["content"], person), (ASK_AGAIN, []))
            self.assertEqual(requests[1]["messages"][:1], requests[0]["messages"])

    def test_a_wrong_record_gets_its_exact_error_once(self):
        done, api, _ = night(["NL-0912"])
        first, second = (batch[0]["params"] for batch in api.batches)
        self.assertEqual({**first, "messages": 0}, {**second, "messages": 0})  # only the conversation has grown
        self.assertEqual(second["messages"][:1], first["messages"])
        self.assertIn("written 2026-04-03, due 2026-03-18", second["messages"][2]["content"][0]["content"])
        self.assertEqual([(c["pattern"], c["repaired"]) for c in store.CHECKS], [("date_order", True)])
        stubborn = SimpleNamespace(type="succeeded", message=answer(**first))
        requests, person = self.one(stubborn, stubborn, document="NL-0912")
        self.assertEqual((len(requests), store.PAY_LIST), (2, []))
        self.assertIn("can't both be right", person[0])
        requests, person = self.one(stubborn, ended("refusal"), document="NL-0912")  # the person gets the error, not only "refusal"
        self.assertIn("can't both be right", person[0])

    def test_after_the_last_round_a_person_takes_over(self):
        requests, person = self.one(*[errored("api_error", "down")] * 9)
        self.assertEqual((len(requests), person), (MAX_ROUNDS, ["no record after 3 tries, api_error: down"]))


class PagesTest(unittest.TestCase):
    def test_a_long_document_goes_out_page_by_page(self):
        requests = page_requests("PF-9060")
        self.assertEqual(list(requests), ["PF-9060-page1", "PF-9060-page2", "PF-9060-page3"])
        for n, (page, params) in enumerate(zip(pages_of("PF-9060"), requests.values()), 1):
            self.assertIn(page, params["messages"][0]["content"])
            self.assertIn(f"page {n} of 3", params["messages"][0]["content"])
        self.assertEqual(page_requests("HP-4417-pdf"), {})  # one page: there is nothing to cut

    def test_read_whole_or_by_page_it_is_the_same_record(self):
        by_page, _, _ = night(["PF-9060"])
        whole, api, _ = night(["PF-9060"], api=Outcomes({"PF-9060": [ended("tool_use", tool_use("t1", PAPER["name"], WHOLE))]}))
        self.assertEqual((sent(api), whole.read["PF-9060"].record), ([["PF-9060"]], by_page.read["PF-9060"].record))

    def test_a_page_that_is_too_long_is_not_cut_again(self):
        got = read_result(errored("invalid_request_error", "prompt is too long"), lambda record: [])
        self.assertEqual(instead("PF-9060-page2", {}, got, "PF-9060"), ("a person", {}))

    def test_the_joined_record_is_checked_and_a_missing_page_stops_it(self):
        done, _, _ = night(["PF-9060"])
        record = done.read["PF-9060"].record
        self.assertEqual((len(record["lines"]), record["stated_total"], record["invoice_date"]), (11, 630.0, "2026-03-30"))
        self.assertEqual(misfits(PAPER["input_schema"], record), [])
        _, api, _ = night(["PF-9060"], HOURS(40), Outcomes({"PF-9060-page2": [errored("api_error", "down"), ended("refusal")]}))
        self.assertEqual(sent(api)[2], ["PF-9060-page2"])  # only the page that failed
        self.assertEqual((store.PAY_LIST, store.HANDOVERS), ([], [{"what": "PF-9060", "reason": "no record after 3 tries, refusal"}]))
        empty = tool_use("t1", PAPER["name"], PAGES["2"] | {"lines": []})
        night(["PF-9060"], api=Outcomes({"PF-9060-page2": [ended("tool_use", empty)]}))
        self.assertEqual(store.PAY_LIST, [])  # the sums of the joined record don't agree
        self.assertIn("total $630.00, lines $346.50", store.HANDOVERS[0]["reason"])

    def test_a_document_that_a_person_has_costs_no_more_requests(self):
        api = Outcomes({"PF-9060-page1": [ended("refusal")], "PF-9060-page2": [errored("api_error", "down")]})
        night(["PF-9060"], HOURS(40), api)
        self.assertEqual((len(api.batches), len(store.HANDOVERS)), (2, 1))  # page 2 would be paid for nothing

    def test_two_pages_that_disagree_are_both_kept(self):
        one, two, three = PAGES.values()
        whole = join([one, two | {"supplier": "PIER  FREIGHT"}, three | {"invoice_number": "PF-9061"}])
        self.assertEqual((whole["supplier"], whole["conflict_detected"]), ("Pier Freight", True))  # capitals make no conflict
        self.assertEqual([v["value"] for v in whole["conflicting_values"]], ["PF-9060", "PF-9061"])
        self.assertFalse(join([one, two, three])["conflict_detected"])


class ReviewTest(unittest.TestCase):
    def setUp(self):
        store.reset()

    def test_the_review_goes_now_and_has_a_time_limit(self):
        api, limits = BatchAPI(), []
        api.with_options = lambda **options: limits.append(options) or api
        self.assertTrue(review_now(api, CHANGE))
        self.assertEqual((len(api.calls), api.batches, len(store.COMMENTS[CHANGE])), (1, [], 2))
        self.assertLess(limits[0]["timeout"] * (limits[0]["max_retries"] + 1), 300)
        self.assertEqual(limits[0]["timeout"], ONE_TRY)

    def test_no_answer_keeps_the_merge_closed(self):
        def late(**request):
            raise CallError(None, "Request timed out.")
        for bad, why in ((late, "no_answer"), (lambda **request: reply("max_tokens", text('{"findings": []}')), "max_tokens")):
            store.reset()
            self.assertFalse(review_now(BatchAPI(answer=bad), CHANGE))
            self.assertNotIn(CHANGE, store.COMMENTS)  # an empty list would say: reviewed, nothing found
            self.assertEqual(store.HANDOVERS, [{"what": CHANGE, "reason": f"not reviewed: {why}"}])

    def test_a_mistake_in_our_own_code_is_not_taken_for_an_error_of_the_api(self):
        with self.assertRaises(KeyError):
            api_error(KeyError("custom_id"))
        with self.assertRaises(LookupError):
            review_now(BatchAPI(), "PR-999")

    def test_an_earlier_review_does_not_open_the_merge(self):
        self.assertTrue(review_now(BatchAPI(), CHANGE))
        self.assertFalse(review_now(BatchAPI(answer=lambda **request: reply("refusal")), CHANGE))


class SampleTest(unittest.TestCase):
    def test_a_new_prompt_goes_to_a_few_documents_as_calls_first(self):
        api = BatchAPI()
        tried = try_on_sample(api, TOMORROW)
        self.assertEqual((len(api.calls), api.batches), (len(SAMPLE), []))  # ordinary calls, no batch
        self.assertTrue(all(call["system"] == TOMORROW for call in api.calls))
        self.assertEqual(passed(tried), SAMPLE)
        batch = full_batch(TOMORROW, TODAY, tried)
        self.assertEqual(list(batch), TODAY)
        self.assertTrue(all(params["system"] == TOMORROW for params in batch.values()))

    def test_no_batch_while_a_sample_fails(self):
        tried = try_on_sample(BatchAPI(), SYSTEM)  # today's prompt reads Noordzee's 04.03.2026 as April 3
        self.assertEqual(tried["NL-0912"].found[0].pattern, "date_order")
        self.assertEqual(full_batch(SYSTEM, TODAY, tried), {})
        self.assertEqual(full_batch(TOMORROW, TODAY, {}), {})  # nothing tried, nothing built


if __name__ == "__main__":
    unittest.main()
