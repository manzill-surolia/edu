"""C2.3: a plan with a hole in it is found before a file changes."""

import copy
import re
import unittest

from checks.plan_check import check_plan, in_short
from choose.survey import PROJECT, load_shop
from demo.migration_session import PLAN_1, PLAN_2
from session.plan_file import as_markdown


class PlanCheckTest(unittest.TestCase):
    def setUp(self):
        self.shop = load_shop()
        self.plan = copy.deepcopy(PLAN_2)

    def finds(self, words: str) -> None:
        self.assertTrue(any(words in finding for finding in check_plan(self.plan, self.shop)), check_plan(self.plan, self.shop))

    def test_the_first_plan_has_five_holes(self):
        findings = check_plan(PLAN_1, self.shop)
        self.assertEqual(len(findings), 5)
        self.assertIn("error-handler.js moves in phase 4, but phase 1 needs it", findings)

    def test_the_second_plan_has_none(self):
        self.assertEqual(check_plan(PLAN_2, self.shop), [])

    def test_a_forgotten_file_and_a_wrong_name_are_found(self):
        self.plan["phases"][2]["files"].remove("src/db/ready.js")
        self.plan["phases"][2]["files"].append("src/db/redy.js")
        self.finds("in no phase: ready.js")
        self.finds("no such file: src/db/redy.js")

    def test_a_code_file_among_the_tests_is_not_covered(self):
        self.plan["phases"][2]["files"].remove("src/db/ready.js")
        self.plan["phases"][2]["tests"].append("src/db/ready.js")
        self.finds("in no phase: ready.js")
        self.finds("named as a test, but is none: ready.js")

    def test_a_phase_must_run_the_tests_of_what_it_changes(self):
        self.plan["phases"][0]["tests"].remove("src/api/users.errors.test.js")
        self.plan["phases"][3]["tests"].append("src/api/users.errors.test.js")
        self.finds("phase 1: leaves out tests of a file it changes")

    def test_a_phase_may_not_change_the_tests_that_judge_it(self):
        self.plan["phases"][0]["files"].append("src/api/users.test.js")
        self.finds("phase 1: changes the tests that judge it")

    def test_everything_in_one_phase_is_no_plan(self):
        files, tests = ([name for phase in self.plan["phases"] for name in phase[key]] for key in ("files", "tests"))
        self.plan["phases"] = [{"name": "All of it", "files": files, "tests": tests}]
        self.finds("one phase only")

    def test_a_plan_in_any_shape_is_a_finding_and_never_a_crash(self):
        for plan in (None, [], {}, {"phases": None}, {"phases": []}, {"phases": [None]}, {"phases": [{"files": None, "tests": []}]},
                     {"phases": [{"files": [1], "tests": "all"}]}, PLAN_2 | {"why": None}, PLAN_2 | {"approach": "both"}):
            self.assertTrue(check_plan(plan, self.shop), plan)
            self.assertIsInstance(in_short(plan), str)

    def test_the_plan_file_is_the_approved_plan(self):
        text = (PROJECT / "plans" / "express-to-fastify.md").read_text(encoding="utf-8")
        self.assertEqual(re.sub(r"(?s)<!--.*?-->\s*", "", text), as_markdown(PLAN_2, self.shop))


if __name__ == "__main__":
    unittest.main()
