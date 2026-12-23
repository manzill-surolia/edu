"""S2.5: the tests decide, and every failure goes back with its case."""

import contextlib
import io
import json
import unittest

from claude_env import ScriptedClient, reply, text
from demo import weight_replies as task
from workflow.iterate import MAX_ATTEMPTS, agree_on_the_task, iterate, run_tests

TESTS = task.EXAMPLES + task.EDGE_CASES


def work(script: list) -> tuple[bool, list[str]]:
    """Runs the whole session. Returns whether it ended green, and every message we sent."""
    client, messages = ScriptedClient(script), []
    with contextlib.redirect_stdout(io.StringIO()):
        request, tests = agree_on_the_task(client, messages, task.IDEA, task.DECISIONS, task.EXAMPLES, task.EDGE_CASES)
        done = iterate(client, messages, request, tests)
    return done, [m["content"] for m in messages if m["role"] == "user"]


class IterateTest(unittest.TestCase):
    def test_failures_go_back_in_one_message_with_input_result_and_expected_value(self):
        done, sent = work(task.SCRIPT)
        self.assertTrue(done)
        self.assertIn("parse_weight('1,5 KG') returned None, expected 1500", sent[-1])
        self.assertIn("parse_weight('2 LB') returned None, expected 907", sent[-1])

    def test_the_two_bugs_interact_so_half_a_fix_is_worse(self):
        only_the_case = task.FIRST.replace("text.replace(", "text.lower().replace(")
        self.assertEqual(run_tests(only_the_case, TESTS)[1], ["parse_weight('1,5 KG') returned 15000, expected 1500"])

    def test_the_interview_comes_before_the_request_for_code(self):
        _, sent = work(task.SCRIPT)
        self.assertIn("Don't write code yet", sent[0])
        self.assertIn("parse_weight('heavy') == None", sent[1])

    def test_code_that_does_not_load_passes_no_test(self):
        self.assertEqual(run_tests("not python", TESTS)[0], 0)

    def test_it_gives_up_after_the_last_attempt(self):
        wrong = reply("end_turn", text(json.dumps({"code": task.FIRST})))
        done, sent = work([task.SCRIPT[0]] + [wrong] * MAX_ATTEMPTS)
        self.assertFalse(done)
        self.assertEqual(len(sent), 1 + MAX_ATTEMPTS)


if __name__ == "__main__":
    unittest.main()
