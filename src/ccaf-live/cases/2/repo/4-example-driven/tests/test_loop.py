"""C2.4: the failing case goes back as a case, and only the cases end the loop."""

import copy
import unittest

from checks.run_code import load_cases
from claude_env import ScriptedClient, reply, text
from demo.signup_session import SENTENCE_ONLY, WITH_EXAMPLES, as_reply, version
from refine.loop import MAX_VERSIONS, with_cases, without_examples
from refine.messages import SENTENCE

CASES = load_cases()


def run(function, script: list) -> tuple[object, list[list[dict]], list[str]]:
    """What the run returned, the messages of every request as they were sent, and the log."""
    sent, log = [], []

    def noted(item):
        def answer(**request):
            sent.append(copy.deepcopy(request["messages"]))
            return item(**request) if callable(item) else item
        return answer

    return function(ScriptedClient([noted(i) for i in script]), CASES, log.append), sent, log


class WithExamplesTest(unittest.TestCase):
    def test_the_request_holds_the_three_examples_and_not_the_fourth_case(self):
        _, sent, _ = run(with_cases, WITH_EXAMPLES)
        first = sent[0][0]["content"]
        self.assertTrue(first.startswith(SENTENCE))
        for case in CASES:
            self.assertEqual(repr(case["output"]) in first, case["in_request"])

    def test_the_failing_case_goes_back_with_input_expected_and_actual(self):
        work, sent, _ = run(with_cases, WITH_EXAMPLES)
        self.assertEqual((work.versions, work.failed), (2, []))
        back = sent[1][-1]["content"]
        for line in ("Test case 4 FAILED", "Input:    {'dateOfBirth': '31/13/2023'}",
                     "Expected: {'dateOfBirth': None, 'errors': ['Invalid date: 31/13/2023']}",
                     "Actual:   {'dateOfBirth': '2023-13-31'}", "Mismatch: dateOfBirth is", "pass: 1, 2, 3."):
            self.assertIn(line, back)

    def test_the_conversation_only_grows(self):
        _, sent, _ = run(with_cases, WITH_EXAMPLES)
        self.assertEqual(sent[1][:len(sent[0])], sent[0])
        self.assertEqual([m["role"] for m in sent[1]], ["user", "assistant", "user"])

    def test_a_repair_that_breaks_an_older_case_is_found_and_said(self):
        breaks = version("examples_2").replace('data["name"].strip()', 'data["name"]')
        work, sent, log = run(with_cases, [as_reply(c) for c in (version("examples_1"), breaks, version("examples_2"))])
        self.assertEqual(work.versions, 3)
        self.assertIn("Test case 1 FAILED: everything is right, and the spaces go away. It passed with your last version.",
                      sent[2][-1]["content"])
        self.assertTrue(any("case 1 FAILED (it passed before)" in line for line in log))

    def test_it_stops_after_the_last_version_and_does_not_call_it_finished(self):
        work, sent, log = run(with_cases, [as_reply(version("examples_1"))] * (MAX_VERSIONS + 1))
        self.assertEqual((len(sent), [r.number for r in work.failed]), (MAX_VERSIONS, [4]))
        self.assertIn("not finished", log[-1])

    def test_code_that_can_not_run_goes_back_with_the_reason(self):
        work, sent, _ = run(with_cases, [as_reply("import os"), as_reply(version("examples_2"))])
        self.assertIn("Your code did not run: it imports os", sent[1][-1]["content"])
        self.assertEqual(work.failed, [])

    def test_a_reply_without_a_version_stops_the_program(self):
        for answer in (reply("max_tokens", text('{"code": "def')), reply("refusal"), reply("end_turn"),
                       reply("end_turn", text("{}")), reply("end_turn", text('{"code": " "}'))):
            with self.assertRaises(SystemExit):
                run(with_cases, [answer])


class WithoutExamplesTest(unittest.TestCase):
    def test_please_fix_it_names_a_topic_and_shows_no_case(self):
        _, sent, _ = run(without_examples, SENTENCE_ONLY)
        self.assertEqual([m["content"] for m in sent[1] if m["role"] == "user"],
                         [SENTENCE, "The spaces are not right yet. Please fix it."])

    def test_a_function_that_meets_the_sentence_ends_the_run(self):
        _, sent, _ = run(without_examples, [as_reply(version("examples_2"))])
        self.assertEqual(len(sent), 1)


if __name__ == "__main__":
    unittest.main()
