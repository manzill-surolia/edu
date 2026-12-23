"""E4.2: calls of one response overlap, and their results go back together."""

import threading
import time
import unittest
from unittest import mock

from claude_env import ScriptedClient, reply
from coordinator.loop import tool_result
from coordinator.parallel import ONE_AT_A_TIME, measure, run_together
from demo import parallel_replies as demo


class ParallelTest(unittest.TestCase):
    def test_both_results_go_back_in_one_message(self):
        client = ScriptedClient(demo.AT_ONCE)
        timing = measure(client, demo.QUESTION, demo.SECONDS)
        self.assertEqual((timing.batches, timing.complete), ([2], True))
        last = client.requests[-1]["messages"][-1]
        self.assertEqual((last["role"], [r["tool_use_id"] for r in last["content"]]), ("user", ["c1", "c2"]))

    def test_the_sequential_run_forbids_a_second_call_and_takes_longer(self):
        client = ScriptedClient(demo.ONE_BY_ONE)
        slow = measure(client, demo.QUESTION, demo.SECONDS, tool_choice=ONE_AT_A_TIME)
        self.assertTrue(client.requests[0]["tool_choice"]["disable_parallel_tool_use"])
        self.assertEqual(slow.batches, [1, 1])
        self.assertGreater(slow.seconds, measure(ScriptedClient(demo.AT_ONCE), demo.QUESTION, demo.SECONDS).seconds)

    def test_a_live_run_really_overlaps(self):
        both_started = threading.Barrier(2, timeout=5)  # opens only when two calls are running at the same time

        def run_one(call: str) -> str:
            both_started.wait()
            return call.upper()

        with mock.patch("coordinator.parallel.LIVE", True):
            self.assertEqual(run_together(["a", "b"], run_one), ["A", "B"])

    def test_a_live_run_measures_the_overlap_and_not_the_number_of_calls(self):
        def slow_call(client, call) -> dict:
            time.sleep(0.2)
            return tool_result(call, "done")

        def one_by_one(calls: list, run_one) -> list:
            return [run_one(call) for call in calls]

        for together, overlapped in ((run_together, True), (one_by_one, False)):
            client = ScriptedClient([reply("tool_use", demo.WEB, demo.DOCS), demo.ANSWER])  # two calls in one response
            with mock.patch.multiple("coordinator.parallel", LIVE=True, run_call=slow_call, run_together=together):
                self.assertEqual(measure(client, demo.QUESTION).overlap > 0.05, overlapped)


if __name__ == "__main__":
    unittest.main()
