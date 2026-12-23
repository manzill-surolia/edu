"""S2.2: a rule follows its glob, and a rule without paths loads every time."""

import unittest

from checks.path_rules import (at_launch, folders_with_tests, ignored_fields, load_for_file, matches, matching,
                               read_rule, read_rules)
from demo.config_session import DRAFT_RULE


class PathRulesTest(unittest.TestCase):
    def setUp(self):
        self.rules = read_rules()

    def test_only_the_rule_without_paths_loads_at_launch(self):
        self.assertEqual([r["name"] for r in at_launch(self.rules)], ["security.md"])

    def test_the_test_rules_follow_the_file_type_into_every_folder(self):
        for folder in folders_with_tests() + ["a/new/folder"]:
            self.assertIn("testing.md", matching(self.rules, f"{folder}/thing.test.ts"))

    def test_the_api_rules_reach_a_handler_in_another_folder(self):
        self.assertEqual(matching(self.rules, "src/refunds/webhook.ts"), ["api.md"])
        self.assertEqual(matching(self.rules, "src/refunds/refunds.ts"), [])

    def test_a_readme_brings_in_nothing(self):
        self.assertEqual(matching(self.rules, "README.md"), [])

    def test_a_rule_loads_once(self):
        in_context: list[str] = []
        self.assertEqual(load_for_file(self.rules, "src/api/orders.ts", in_context), ["api.md"])
        self.assertEqual(load_for_file(self.rules, "src/api/quotes.ts", in_context), [])

    def test_one_star_stays_in_its_folder(self):
        self.assertTrue(matches("src/web/*.tsx", "src/web/ParcelCard.tsx"))
        self.assertFalse(matches("src/web/*.tsx", "src/web/cards/ParcelCard.tsx"))

    def test_a_wrong_field_name_leaves_the_rule_without_paths(self):
        draft = read_rule(DRAFT_RULE)
        self.assertEqual((ignored_fields(draft), draft["paths"]), (["globs"], []))


if __name__ == "__main__":
    unittest.main()
