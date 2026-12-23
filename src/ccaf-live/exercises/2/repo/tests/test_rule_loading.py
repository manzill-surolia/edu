"""E2.2: a rule loads only for files that match its paths."""

import unittest

from checks.rule_loading import EXPECTED, RULES, matches, rules_for, run_session
from checks.team import split_frontmatter


def session(*actions) -> list[str]:
    return run_session(list(actions), log=lambda line: None)


class RuleLoadingTest(unittest.TestCase):
    def test_each_file_gets_exactly_its_rules(self):
        for file, expected in EXPECTED.items():
            self.assertEqual(rules_for(file), expected, file)

    def test_the_glob_looks_at_the_name_not_at_a_folder_called_tests(self):
        self.assertEqual(rules_for("tests/test_rule_loading.py"), [])

    def test_a_rule_without_paths_is_there_from_the_start(self):
        self.assertIsNone(RULES["privacy.md"])
        self.assertEqual(session(), ["privacy.md"])

    def test_a_rule_loads_once_and_not_for_a_shell_command(self):
        self.assertEqual(session(("Edit", "src/api/bookings.ts"), ("Read", "src/api/bookings.ts")), ["privacy.md", "api.md"])
        self.assertEqual(session(("Bash sed -i", "src/api/bookings.ts")), ["privacy.md"])

    def test_the_glob_signs(self):
        self.assertTrue(matches("src/**/*.{ts,tsx}", "src/ui/BookingForm.tsx"))
        self.assertTrue(matches("*.md", "docs/old/notes.md"))
        self.assertFalse(matches("src/lib/*.ts", "src/lib/old/nights.ts"))

    def test_a_list_can_be_written_in_every_way_claude_code_accepts(self):
        both = ["src/api/**/*", "src/ui/*.{ts,tsx}"]
        for written in ('["src/api/**/*", "src/ui/*.{ts,tsx}"]',
                        '\n  - "src/api/**/*"\n  - src/ui/*.{ts,tsx}',
                        "src/api/**/*, src/ui/*.{ts,tsx}"):
            self.assertEqual(split_frontmatter(f"---\npaths: {written}\n---\nText\n")[0], {"paths": both}, written)

    def test_a_misnamed_field_leaves_the_rule_without_paths(self):
        self.assertNotIn("paths", split_frontmatter('---\nglobs: ["src/api/**/*"]\n---\nText\n')[0])


if __name__ == "__main__":
    unittest.main()
