"""C5.4: only what failed goes out again, and a pull request is done when all of it is there."""

import sys
import types
import unittest
from types import SimpleNamespace
from unittest import mock

from demo.pretend_api import TROUBLE, PretendAPI, succeeded
from pull_requests.backlog import backlog
from recovery.batches import first_batch
from recovery.causes import Try
from recovery.night import Night
from recovery.report import lines, report
from recovery.request import custom_id, read_id
from tests.helpers import PULLS, night_of, retry, send, small_night


class NightTest(unittest.TestCase):
    def test_every_request_has_its_own_valid_custom_id_and_the_way_back(self):
        ids = [request["custom_id"] for request in first_batch(backlog())]
        self.assertEqual(len(set(ids)), 200)
        for unit in [*ids, custom_id(1064, 12, 95)]:
            self.assertRegex(unit, r"^[a-zA-Z0-9_-]{1,64}$")
            self.assertEqual(custom_id(*read_id(unit)), unit)
        for wrong in (None, "", "1064", "pr-1064-chunk-4of3", "pr-1064-chunk-0of3", "pr-1064\n", "pr-", 7):
            with self.assertRaises(ValueError):
                read_id(wrong)

    def test_a_whole_night(self):
        api = PretendAPI(TROUBLE)
        night = night_of(api, backlog())
        self.assertEqual(report(night)["done"], 180)
        sent = retry(api, night)
        self.assertEqual(len(sent), 41)
        failed = {number for number in night.pulls if not night.tries[custom_id(number)][0].code}
        self.assertEqual({read_id(unit)[0] for unit in sent}, failed - {1081, 1123, 1195})  # these three need a person
        end = report(night)
        self.assertEqual((end["done"], end["done_at_once"], end["untested"]), (195, 180, {}))
        self.assertEqual(end["next_batch"], ["pr-1104-chunk-2of3", "pr-1164"])
        self.assertEqual(list(end["person"]), ["1081", "1123", "1195"])

    def test_the_same_requests_again_fail_again_when_they_are_too_long(self):
        api, night = small_night(1064, 1081)
        for room in (16000, 64000):  # more max_tokens is no help: it is room for the answer
            requests = first_batch(list(night.pulls.values()))
            send(api, night, [r | {"params": r["params"] | {"max_tokens": room}} for r in requests])
            self.assertEqual(report(night)["done"], 0)

    def test_the_order_of_the_results_does_not_matter(self):
        api, night = small_night(1005, 1006, 1064)
        retry(api, night)
        other = Night(list(night.pulls.values()), night.window, night.count)
        for results in api.batches.values():
            other.read(reversed(results))
        for number in night.pulls:
            self.assertEqual(other.tests(number), night.tests(number))
            self.assertIn(f"from {PULLS[number].path[:-3].replace('/', '.')} import", "".join(night.tests(number).values()))

    def test_two_of_three_chunks_are_not_a_result(self):
        api, night = small_night(1104)
        self.assertEqual(retry(api, night), ["pr-1104-chunk-1of3", "pr-1104-chunk-2of3", "pr-1104-chunk-3of3"])
        self.assertEqual(night.tests(1104), {})
        self.assertEqual(retry(api, night), ["pr-1104-chunk-2of3"])  # the good chunks don't go out again
        self.assertEqual(len(night.tests(1104)), 3)

    def test_the_tests_of_the_chunks_run_and_cover_the_whole_file(self):
        api, night = small_night(1064)
        retry(api, night)
        module, package = types.ModuleType("prices.france_freight"), types.ModuleType("prices")
        exec(PULLS[1064].source, module.__dict__)  # the pretend file isn't on disk
        ran = 0
        with mock.patch.dict(sys.modules, {"prices": package, "prices.france_freight": module}):
            for code in night.tests(1064).values():
                space: dict = {"__name__": "generated"}
                exec(code, space)
                result = unittest.TestResult()
                unittest.defaultTestLoader.loadTestsFromTestCase(space["PricesTest"]).run(result)
                self.assertTrue(result.wasSuccessful())
                ran += result.testsRun
        self.assertEqual(ran, 95)

    def test_a_function_without_a_test_is_named(self):
        _, night = small_night(1005)
        code = "from prices.australia_returns import area_01, area_02\n\n\ndef test_it():\n    assert area_01(1)\n"
        night.tries["pr-1005"] = [Try(code=code)]
        end = report(night)
        self.assertEqual(end["untested"]["1005"][0], "area_02")  # it is imported, and that is no test
        self.assertNotIn("area_01", end["untested"]["1005"])
        self.assertIn(f"1005 ({len(end['untested']['1005'])})", "\n".join(lines(end)))

    def test_a_result_that_nobody_here_asked_for_is_an_error(self):
        _, night = small_night(1005)
        for unit in ("pr-9999", "msg-1", None):
            with self.assertRaises(ValueError):
                night.read([SimpleNamespace(custom_id=unit, result=succeeded("{}"))])

    def test_a_missing_result_is_not_sent_again_blindly(self):
        api, night = small_night(1064)
        plan = night.next_batch()
        batch = api.messages.batches.create(requests=plan.requests)
        night.read(list(api.messages.batches.results(batch.id))[:2])
        self.assertIn("has no result", night.next_batch().person[1064])


if __name__ == "__main__":
    unittest.main()
