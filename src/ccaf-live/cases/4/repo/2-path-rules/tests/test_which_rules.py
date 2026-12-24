"""C4.2: every test file gets the conventions of its own area, and of no other. The first test guards the project."""

import unittest

from checks.coverage import TEST_FILE, find_tests, pattern_problems, problems, style_of
from checks.rule_loader import PROJECT, Rule, conventions, read_setup
from checks.which_rules import after_opening, names, says_about, write_a_new_test
from demo.work import MODEL_TEST, NEW_TEST, TWO_AREAS

BEFORE, AFTER = read_setup(PROJECT / "before"), read_setup(PROJECT)
FILES = find_tests()


class WhichRulesTest(unittest.TestCase):
    def test_every_test_file_has_one_rule_and_it_is_the_right_one(self):
        self.assertTrue(FILES)
        self.assertEqual(problems(FILES, AFTER.rules), [])

    def test_before_every_test_file_got_all_three_sets(self):
        for file in FILES:
            self.assertEqual(names(after_opening(BEFORE, file)), "frontend, api, database", file)

    def test_two_of_the_old_sets_say_the_opposite(self):
        sets = conventions(after_opening(BEFORE, MODEL_TEST).context)
        self.assertEqual(says_about("mock", sets["api"]), "Mock the models.")
        self.assertEqual(says_about("mock", sets["database"]), "Never mock a model.")

    def test_the_move_lost_nothing_and_copied_nothing(self):
        moved = conventions({rule.name: rule.text for rule in AFTER.rules})
        self.assertEqual(moved, conventions({"CLAUDE.md": BEFORE.claude_md}))
        self.assertEqual(conventions({"CLAUDE.md": AFTER.claude_md}), {})  # or they would still load every time

    def test_each_rule_holds_the_set_that_its_name_says(self):
        for rule in AFTER.rules:
            self.assertEqual([f"testing-{area}.md" for area in conventions({rule.name: rule.text})], [rule.name])

    def test_a_session_that_goes_on_to_another_area_has_both_sets(self):
        self.assertEqual(names(after_opening(AFTER, *TWO_AREAS)), "frontend, database")

    def test_the_command_brings_the_rule_in_before_the_tests_are_written(self):
        self.assertEqual(write_a_new_test(AFTER, NEW_TEST, create_first=False), ("no test conventions", ["testing-frontend.md"]))
        self.assertEqual(write_a_new_test(AFTER, NEW_TEST, create_first=True), ("frontend", []))

    def test_opening_the_source_file_brings_no_test_rule(self):
        self.assertEqual(names(after_opening(AFTER, "src/components/Button.tsx")), "no test conventions")


class CoverageTest(unittest.TestCase):
    """The check itself: it has to find what Claude Code never complains about."""

    def found(self, file: str, text: str = "supertest", rules=AFTER.rules) -> list[str]:
        return [p for p in problems({**FILES, file: text}, rules) if p.startswith(file)]

    def test_a_test_in_a_new_sub_folder_is_covered(self):
        self.assertEqual(self.found("src/pages/settings/Plan.test.tsx", "@testing-library/react"), [])

    def test_a_test_in_a_new_folder_or_with_another_ending_is_reported(self):
        for file in ("src/jobs/cleanUp.test.js", "src/api/routes/plans.test.ts", "src/api/routes/plans.spec.js"):
            self.assertEqual(self.found(file), [f"{file}: NO RULE"])

    def test_the_search_finds_every_file_that_jest_would_run(self):
        for name in ("src/a/b.test.js", "src/a/b.spec.ts", "src/a/__tests__/b.jsx", "src/a/test.js", "src/a/b.test.mjs"):
            self.assertRegex(name, TEST_FILE)
        for name in ("src/a/latest.js", "src/a/Button.test.tsx.snap", "src/a/contest.ts", "src/README.md"):
            self.assertNotRegex(name, TEST_FILE)

    def test_two_rules_for_one_file_are_reported(self):
        wide = Rule("testing-wide.md", ("**/*.test.js",), "")
        self.assertEqual(self.found("src/api/plans.test.js", rules=(*AFTER.rules, wide)),
                         ["src/api/plans.test.js: testing-api.md and testing-wide.md"])

    def test_a_test_written_in_the_style_of_another_area_is_reported(self):
        self.assertEqual(style_of('render(<User />) "@testing-library/react" sequelize.sync({})'), "database and frontend")
        self.assertEqual(self.found("src/models/Plan.test.js", "@testing-library/react"),
                         ["src/models/Plan.test.js: gets testing-database.md, but uses the tools of frontend"])

    def test_a_pattern_that_matches_nothing_and_a_rule_without_paths_are_reported(self):
        typo, always = Rule("testing-x.md", ("src/component/**/*.test.tsx",), ""), Rule("testing-y.md", (), "")
        self.assertEqual(pattern_problems(FILES, (*AFTER.rules, typo, always)),
                         ["testing-y.md: no paths, so it loads in every session",
                          "testing-x.md: src/component/**/*.test.tsx matches no test file"])


if __name__ == "__main__":
    unittest.main()
