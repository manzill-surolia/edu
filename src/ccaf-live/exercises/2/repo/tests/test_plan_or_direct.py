"""E2.5: the size of the task picks the mode, and planning changes no file."""

import unittest

from checks.stand_in import project_files
from demo.plan_replies import SCRIPTS
from workflow.plan_or_direct import TASKS, choose_mode, plan_then_build, request


class PlanOrDirectTest(unittest.TestCase):
    def test_one_file_goes_direct_many_files_or_approaches_get_a_plan(self):
        files = project_files()
        self.assertEqual({name: choose_mode(task, files)[0] for name, task in TASKS.items()},
                         {"bug fix": "direct", "migration": "plan", "feature": "plan"})

    def test_no_edit_goes_through_before_the_plan_is_approved(self):
        for name, script in SCRIPTS.items():
            files = project_files()
            planned, built = plan_then_build(request(TASKS[name]), script["plan"], script["build"], script["approval"], files)
            self.assertEqual(planned["edited"], [], name)
            self.assertTrue(built["edited"], name)

    def test_the_code_follows_the_choice_that_came_with_the_approval(self):
        files, script = project_files(), SCRIPTS["feature"]
        plan_then_build(request(TASKS["feature"]), script["plan"], script["build"], script["approval"], files)
        self.assertIn("first person", script["approval"])
        self.assertIn("HOLD_HOURS = 24", files["src/lib/waitlist.ts"])


if __name__ == "__main__":
    unittest.main()
