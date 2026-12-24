"""C4.3: stop_reason decides when the exploration is over. No word, no missing tool call and no number does."""

import unittest

from agent.explorer import MAX_ROUNDS, explore_codebase
from agent.prompts import SYSTEM
from before.explorer import MAX_ITERATIONS, waits_for_a_word, waits_for_no_tool_call
from claude_env import ScriptedClient, reply, text, tool_use
from demo.scripted_claude import claude, never_ends
from evals.flow_check import FLOW, QUESTION, steps_read, steps_told


def grep(block_id: str, pattern: str = "login"):
    return tool_use(block_id, "Grep", {"pattern": pattern})


class Recorder(ScriptedClient):
    """Also keeps a copy of the messages of every request. The loop's own list keeps growing."""

    def _create(self, **request):
        self.sent = [*getattr(self, "sent", []), list(request["messages"])]
        return super()._create(**request)


def explore(*replies, loop=explore_codebase, **options):
    client = Recorder(list(replies))
    return loop(client, QUESTION, **options), client


class TheLoop(unittest.TestCase):
    def test_it_goes_on_at_tool_use_and_stops_at_end_turn(self):
        run, client = explore(reply("tool_use", grep("a")), reply("tool_use", grep("b")), reply("end_turn", text("Done.")),
                              reply("end_turn", text("one call too many")))
        self.assertEqual(len(client.requests), 3)
        self.assertEqual((run.answer, run.finished, run.rounds), ("Done.", True, 3))

    def test_no_word_beside_a_tool_call_ends_it(self):
        said = "Summary: the flow is complete. DONE. One last look."
        run, _ = explore(reply("tool_use", text(said), grep("a")), reply("end_turn", text("web/login.py")))
        self.assertEqual((run.calls, run.answer), (["Grep login"], "web/login.py"))

    def test_two_searches_that_look_alike_do_not_end_it(self):
        run, _ = explore(reply("tool_use", grep("a", "login")), reply("tool_use", grep("b", "login\\(")), reply("end_turn", text("Found.")))
        self.assertEqual((run.calls, run.finished), (["Grep login", "Grep login\\("], True))

    def test_every_call_gets_its_result_in_one_message(self):
        _, client = explore(reply("tool_use", text("Three at once."), grep("a"), tool_use("b", "Read", {"file_path": "no/such.py"}),
                                  tool_use("c", "Bash", {"command": "ls"})), reply("end_turn", text("Done.")))
        question, asked, answered = client.sent[1]
        self.assertEqual([question["role"], asked["role"], answered["role"]], ["user", "assistant", "user"])
        self.assertEqual([(r["type"], r["tool_use_id"], r["is_error"]) for r in answered["content"]],
                         [("tool_result", "a", False), ("tool_result", "b", True), ("tool_result", "c", True)])

    def test_the_conversation_only_grows(self):
        _, client = explore(*[claude()] * 10)
        for earlier, later in zip(client.sent, client.sent[1:]):
            self.assertEqual(later[:len(earlier)], earlier)
        self.assertEqual({r["system"] for r in client.requests}, {SYSTEM})
        self.assertTrue(all(r["tools"] is client.requests[0]["tools"] for r in client.requests))

    def test_a_reply_that_was_cut_off_is_not_an_answer_and_runs_nothing(self):
        run, _ = explore(reply("max_tokens", text("The login starts in"), grep("a")))
        self.assertEqual((run.finished, run.calls), (False, []))
        self.assertTrue(run.report().startswith("UNFINISHED (max_tokens)"))

    def test_a_refusal_or_an_empty_reply_is_not_an_answer(self):
        for last in (reply("refusal"), reply("end_turn"), reply("end_turn", text("  ")), reply("pause_turn", text("Wait."))):
            run, _ = explore(reply("tool_use", grep("a")), last)
            self.assertFalse(run.finished)
            self.assertIn("UNFINISHED", run.report())

    def test_the_limit_reports_an_unfinished_run(self):
        run, client = explore(*[never_ends] * 100)
        self.assertEqual((len(client.requests), run.finished), (MAX_ROUNDS, False))
        self.assertIn(f"UNFINISHED (limit of {MAX_ROUNDS} rounds)", run.report())


class BeforeAndAfter(unittest.TestCase):
    """The same scripted replies, with the old loops and the new one."""

    def test_the_word_ends_the_old_loop_with_half_a_trace(self):
        old, _ = explore(*[claude("early word")] * 20, loop=waits_for_a_word)
        self.assertEqual((old.rounds, old.finished, len(steps_told(old))), (4, True, 2))
        self.assertEqual(len(old.calls), 3)  # the three files it asked for in round 4 were never read

    def test_without_the_word_the_old_loop_runs_to_its_cap(self):
        old, _ = explore(*[claude("no word")] * 20, loop=waits_for_a_word)
        self.assertEqual((old.rounds, len(steps_read(old)), len(steps_told(old))), (MAX_ITERATIONS, 6, 0))
        self.assertTrue(all(call.startswith("Grep") for call in old.calls[-3:]))

    def test_no_tool_call_is_not_the_end_either(self):
        old, _ = explore(*[claude("cut off")] * 20, loop=waits_for_no_tool_call)
        self.assertTrue(old.finished)  # it says so, but half of the answer is missing
        self.assertLess(len(steps_told(old)), len(FLOW))

    def test_the_new_loop_finds_the_flow_with_both_wordings(self):
        for wording in ("early word", "no word"):
            new, _ = explore(*[claude(wording)] * 20)
            self.assertEqual((new.stopped_by, new.rounds, steps_told(new)), ("end_turn", 7, [step["file"] for step in FLOW]))

    def test_the_new_loop_says_that_a_cut_off_answer_is_unfinished(self):
        new, _ = explore(*[claude("cut off")] * 20)
        self.assertEqual((new.finished, new.stopped_by), (False, "max_tokens"))


if __name__ == "__main__":
    unittest.main()
