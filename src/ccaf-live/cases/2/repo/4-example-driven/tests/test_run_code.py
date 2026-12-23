"""C2.4: only an exact result passes, and code that can't be used is a failure, never a crash."""

import contextlib
import copy
import io
import sys
import unittest
from unittest import mock

from checks import run_code
from checks.requirements import look
from checks.run_code import NotRun, load, load_cases, run_cases
from demo.signup_session import version

CASES = load_cases()


def failed(code: str) -> dict[int, str]:
    """{number of the failing case: where it differs}"""
    return {r.number: "; ".join(r.differs) for r in run_cases(load(code), CASES) if r.differs}


class CasesTest(unittest.TestCase):
    def test_the_first_version_passes_the_examples_and_fails_the_case_held_back(self):
        self.assertEqual([c["in_request"] for c in CASES], [True, True, True, False])
        wrong = failed(version("examples_1"))
        self.assertEqual(list(wrong), [4])
        self.assertIn("dateOfBirth is '2023-13-31', should be None", wrong[4])
        self.assertIn("errors is missing", wrong[4])

    def test_the_second_version_passes_everything(self):
        self.assertEqual(failed(version("examples_2")), {})

    def test_a_function_that_only_knows_the_examples_fails(self):
        known = [(c["input"], c["output"]) for c in CASES if c["in_request"]]
        code = f"def transform_user_data(data):\n    for given, result in {known!r}:\n        if data == given:\n            return result"
        self.assertEqual(list(failed(code)), [4])

    def test_the_sentence_alone_meets_other_requirements_each_time(self):
        self.assertEqual(look(load(version("sentence_1")), CASES)[0], {"dates": True, "spaces": False, "addresses": True})
        self.assertEqual(look(load(version("sentence_2")), CASES)[0], {"dates": True, "spaces": True, "addresses": False})
        for name in ("sentence_1", "sentence_2"):  # and the exact result, which nobody told Claude, is never met
            self.assertEqual(list(failed(version(name))), [1, 2, 3, 4])

    def test_the_command_for_a_file_tells_pass_from_fail(self):
        for name, code, words in (("examples_1", 1, "3 of 4 cases pass"), ("examples_2", 0, "4 of 4 cases pass"), ("none", 2, "usage:")):
            with mock.patch("sys.argv", ["run_code", f"demo/versions/{name}.py"]), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(run_code.main(), code)
            self.assertIn(words, out.getvalue())


class TricksTest(unittest.TestCase):
    """Results that look right to a quick check."""

    def test_an_object_that_equals_everything_does_not_pass(self):
        code = ("class Yes(dict):\n    def __eq__(self, other):\n        return True\n"
                "def transform_user_data(data):\n    return Yes()")
        self.assertEqual(list(failed(code)), [1, 2, 3, 4])

    def test_the_type_counts_too(self):
        as_tuple = version("examples_2").replace('result["errors"] = errors', 'result["errors"] = tuple(errors)')
        self.assertEqual(list(failed(as_tuple)), [2, 3, 4])

    def test_a_function_that_remembers_the_last_form_is_found(self):
        keeps = version("examples_2").replace("def transform_user_data(data):\n    result, errors = {}, []",
                                              "errors = []\n\ndef transform_user_data(data):\n    result = {}")
        self.assertIn(3, failed(keeps))

    def test_a_function_that_changes_its_input_does_not_change_the_cases(self):
        before = copy.deepcopy(CASES)
        failed("def transform_user_data(data):\n    data.clear()\n    return data")
        self.assertEqual(CASES, before)


class UnusableCodeTest(unittest.TestCase):
    def why(self, code: str) -> str:
        with self.assertRaises(NotRun) as stop:
            load(code)({})
        self.assertEqual(len(failed(code)), 4)
        return str(stop.exception)

    def test_the_reason_is_named(self):
        self.assertIn("not Python that loads", self.why("Here is your function:"))
        self.assertIn("no function transform_user_data", self.why("def transform(data):\n    return data"))
        self.assertIn("no function transform_user_data", self.why("transform_user_data = 3"))
        self.assertIn("ZeroDivisionError", self.why("1 / 0"))

    def test_code_that_reaches_for_the_computer_is_not_run(self):
        self.assertIn("imports os", self.why("import re, os\nos.remove('x')"))
        self.assertIn("imports subprocess", self.why("def transform_user_data(data):\n    from subprocess import run"))
        self.assertIn("uses __class__", self.why("x = ().__class__"))
        self.assertIn("NameError", self.why("open('.env')"))

    def test_code_is_read_before_anybody_is_asked_and_a_no_stops_it(self):
        asked = []
        load("import os", asked.append)
        self.assertEqual(asked, [])
        with self.assertRaises(SystemExit):
            load("print('hello')", lambda code: sys.exit("Not run."))

    def test_ordinary_habits_are_fine(self):
        code = ("from __future__ import annotations\nfrom typing import Any\n" + version("examples_2")
                + '\nif __name__ == "__main__":\n    raise ValueError\nprint(transform_user_data({}))\n')
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(failed(code), {})
        self.assertEqual(out.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
