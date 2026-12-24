"""C4.2: the reader follows the memory docs of Claude Code: patterns, `paths`, and when a rule arrives."""

import unittest

from checks.rule_loader import PROJECT, Session, Setup, matches, read_rule, read_setup, rules_for

AFTER = read_setup(PROJECT)


def rule(front: str):
    return read_rule("r.md", f"---\n{front}\n---\n\n# API tests\n")


class PatternTest(unittest.TestCase):
    def test_two_stars_cross_folders_and_one_does_not(self):
        self.assertTrue(matches("src/api/**/*.test.js", "src/api/users.test.js"))
        self.assertTrue(matches("src/api/**/*.test.js", "src/api/routes/admin/users.test.js"))
        self.assertFalse(matches("src/api/*.test.js", "src/api/routes/users.test.js"))
        self.assertFalse(matches("src/api/**/*.test.js", "old/src/api/users.test.js"))

    def test_other_signs(self):
        self.assertTrue(matches("src/hooks/**/*.test.{ts,tsx}", "src/hooks/useUser.test.tsx"))
        self.assertTrue(matches("*.test.js", "src/db/addUsers.test.js"))  # no slash: in every folder
        self.assertFalse(matches("/*.test.js", "src/db/addUsers.test.js"))  # only in the project's own folder
        with self.assertRaises(ValueError):
            matches("src/[ab]/*.js", "src/a/x.js")  # not known here: no answer is better than a wrong one


class ReadRuleTest(unittest.TestCase):
    def test_the_three_ways_to_write_paths(self):
        both = ("src/api/**/*.test.js", "src/db/*.{js,ts}")
        for front in ('paths:\n  - "src/api/**/*.test.js"  # routes\n  - src/db/*.{js,ts}',
                      'paths: ["src/api/**/*.test.js", "src/db/*.{js,ts}"]',
                      "paths: src/api/**/*.test.js, src/db/*.{js,ts}"):
            self.assertEqual(rule(front).paths, both, front)

    def test_a_field_called_globs_makes_the_rule_load_in_every_session(self):
        wrong = rule('globs: ["src/api/**/*.test.js"]')
        self.assertEqual(wrong.paths, ())
        self.assertIn("r.md", Session(Setup("", (wrong,))).context)  # before any file is opened

    def test_an_unquoted_star_in_a_list_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "put quotes around"):
            rule("paths:\n  - **/*.test.js")

    def test_comments_never_reach_claude(self):
        for text in (AFTER.claude_md, read_setup(PROJECT / "before").claude_md, *(r.text for r in AFTER.rules)):
            self.assertNotIn("C4.2", text)


class SessionTest(unittest.TestCase):
    def test_a_rule_arrives_once_and_only_for_claudes_file_tools(self):
        session = Session(AFTER)
        self.assertEqual(session.use("Bash", "src/models/User.test.js"), [])  # sed -i changes the file; no rule
        self.assertEqual(session.use("Edit", "src/models/User.test.js"), ["testing-database.md"])
        self.assertEqual(session.use("Read", "src/db/addUsers.test.js"), [])  # it is there already

    def test_one_file_can_be_written_in_several_ways(self):
        for path in ("./src/db/addUsers.test.js", "src\\db\\addUsers.test.js", "src/api/../db/addUsers.test.js"):
            self.assertEqual([r.name for r in rules_for(path, AFTER.rules)], ["testing-database.md"], path)

    def test_no_path_or_a_path_outside_the_project_is_an_error(self):
        for path in (None, "", "  ", 7, "../other/src/db/x.test.js", "/etc/x.test.js", "C:\\x.test.js", "~/x.test.js"):
            with self.assertRaises(ValueError, msg=repr(path)):
                rules_for(path, AFTER.rules)


if __name__ == "__main__":
    unittest.main()
