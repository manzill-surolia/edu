"""S3.2: the plan is checked before the work, and coverage is counted from finished work."""

import unittest

from claude_env import ScriptedClient, reply, text
from coordinator.decompose import research
from demo.narrow_plan import COMPLETE, NARROW, SCRIPT, SECONDS


class DecomposeTest(unittest.TestCase):
    def test_a_plan_that_misses_an_area_starts_nothing(self):
        client = ScriptedClient([NARROW, reply("end_turn", text("I give up."))])
        _, not_researched = research(client, pretend_seconds=SECONDS)
        self.assertEqual(len(client.requests), 2)  # both from the coordinator: no subagent ran
        sent_back = client.requests[1]["messages"][2]["content"]
        self.assertTrue(all(r["is_error"] and "buildings, streets, people, cost" in r["content"] for r in sent_back))
        self.assertEqual(len(not_researched), 5)

    def test_a_complete_plan_covers_every_area(self):
        client = ScriptedClient(SCRIPT)
        answer, not_researched = research(client, pretend_seconds=SECONDS)
        self.assertTrue(answer.finished)
        self.assertEqual(not_researched, [])
        self.assertEqual([r["tool_use_id"] for r in client.requests[-1]["messages"][4]["content"]], ["a1", "a2", "a3", "a4", "a5"])

    def test_a_subagent_that_stops_early_covers_nothing(self):
        done = reply("end_turn", text("Found it."))
        client = ScriptedClient([COMPLETE, reply("max_tokens"), done, done, done, done, reply("end_turn", text("Done."))])
        self.assertEqual(research(client, pretend_seconds=SECONDS)[1], ["greenery"])

    def test_the_calls_really_run_side_by_side(self):
        import threading
        together = threading.Barrier(5, timeout=10)  # opens only when five subagents are at work at once

        def meet(**_request):
            together.wait()
            return reply("end_turn", text("Found it."))

        client = ScriptedClient([COMPLETE, meet, meet, meet, meet, meet, reply("end_turn", text("Done."))])
        self.assertEqual(research(client)[1], [])


if __name__ == "__main__":
    unittest.main()
