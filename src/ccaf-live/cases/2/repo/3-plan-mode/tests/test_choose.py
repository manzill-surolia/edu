"""C2.3: plan when something is undecided or many files change together; edit one clear change at once."""

import unittest

from checks.contract import read_routes
from choose.mode import agreement, choose, size_of, what_to_type
from choose.survey import ERROR_HANDLER, affected, load_shop, needs
from demo.migration_session import REQUESTS


class ChooseTest(unittest.TestCase):
    def setUp(self):
        self.shop = load_shop()
        self.requests = {r["id"]: r for r in REQUESTS}

    def mode(self, request_id: str, **change) -> str:
        request = self.requests[request_id] | change
        return choose(request, size_of(request, self.shop))[0]

    def test_the_migration_touches_47_files_and_12_routes(self):
        self.assertEqual(len(affected(self.shop)), 47)
        self.assertEqual(len(read_routes(self.shop)), 12)
        self.assertNotIn("src/models/user.js", affected(self.shop))

    def test_a_shared_part_that_no_line_names_is_found(self):
        self.assertNotIn("error-handler", self.shop["src/api/users.js"])
        self.assertIn(ERROR_HANDLER, needs(self.shop, "src/api/users.js"))

    def test_few_files_with_an_open_question_still_need_a_plan(self):
        self.assertEqual(size_of(self.requests["SHOP-143"], self.shop), 2)
        self.assertEqual(self.mode("SHOP-143"), "plan")
        self.assertEqual(self.mode("SHOP-143", undecided=[]), "direct")

    def test_many_files_need_a_plan_with_nothing_undecided(self):
        self.assertEqual(self.mode("SHOP-140", undecided=[]), "plan")

    def test_one_clear_fix_is_edited_at_once_in_a_shared_part_too(self):
        self.assertEqual([self.mode(i) for i in ("SHOP-141", "SHOP-142", "SHOP-144")], ["direct"] * 3)

    def test_both_signs_together_choose_as_the_team_does(self):
        self.assertEqual(agreement(REQUESTS, self.shop), (7, 5))

    def test_the_command_names_the_mode(self):
        self.assertIn("--permission-mode plan", what_to_type(self.requests["SHOP-140"], "plan"))
        self.assertIn("--permission-mode acceptEdits", what_to_type(self.requests["SHOP-141"], "direct"))


if __name__ == "__main__":
    unittest.main()
