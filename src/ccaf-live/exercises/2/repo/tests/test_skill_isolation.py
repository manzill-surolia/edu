"""E2.3: the fork keeps the work out of the main conversation, and the skill can't edit."""

import unittest

from checks.skill_isolation import SKILL, permission, run_skill, size
from checks.stand_in import project_files
from checks.team import read_frontmatter
from demo.impact_replies import ANSWER, ARGUMENT, EARLIER, SCRIPT


class SkillIsolationTest(unittest.TestCase):
    def setUp(self):
        self.chat, self.files = list(EARLIER), project_files()

    def test_only_the_command_and_the_answer_come_back(self):
        run_skill(ARGUMENT, self.chat, SCRIPT, self.files)
        self.assertEqual([m["content"] for m in self.chat[len(EARLIER):]], ["/impact moment", ANSWER])

    def test_the_fork_does_not_see_the_conversation(self):
        work, _ = run_skill(ARGUMENT, self.chat, SCRIPT, self.files)
        self.assertNotIn("Ben is on holiday", str(work))

    def test_without_the_fork_the_file_contents_land_in_the_chat(self):
        run_skill(ARGUMENT, self.chat, SCRIPT, self.files, fork=False)
        self.assertIn("import moment", str(self.chat))

    def test_the_edit_is_blocked(self):
        _, decisions = run_skill(ARGUMENT, self.chat, SCRIPT, self.files)
        self.assertIn("Edit: blocked", decisions)
        self.assertEqual(self.files, project_files())

    def test_allowed_tools_pre_approves_and_disallowed_tools_blocks(self):
        skill, _ = read_frontmatter(SKILL)
        self.assertEqual(permission("Bash", "npx vitest run src/lib/nights.test.ts", skill), "runs without asking (allowed-tools)")
        self.assertEqual(permission("Bash", "npx vitest run src/lib/nights.test.ts", {}), "asks you first")
        self.assertEqual(permission("Bash", "npm install", skill), "asks you first")
        self.assertEqual(permission("Edit", "", skill), "blocked")

    def test_reading_and_searching_need_no_allowed_tools(self):
        for tool, call in [("Read", "src/lib/nights.ts"), ("Grep", ""), ("Glob", ""), ("Bash", "grep -rn moment src")]:
            self.assertEqual(permission(tool, call, {}), "runs without asking (read-only)", call or tool)

    def test_the_tools_can_be_a_list_too(self):
        skill = {"allowed-tools": ["Read", "Bash(npm test *)"], "disallowed-tools": ["Edit", "Write"]}
        self.assertEqual(permission("Bash", "npm test src/lib", skill), "runs without asking (allowed-tools)")
        self.assertEqual(permission("Write", "", skill), "blocked")

    def test_sizes_count_what_a_model_reads_not_python_objects(self):
        forked, inline = list(EARLIER), list(EARLIER)
        run_skill(ARGUMENT, forked, SCRIPT, self.files)
        run_skill(ARGUMENT, inline, SCRIPT, self.files, fork=False)
        self.assertEqual(size(forked) - size(EARLIER), len("/impact moment") + len(ANSWER))
        self.assertLess(size(inline), len(str([m["content"] for m in inline])))  # no repr() of SDK-shaped objects

    def test_a_deny_rule_in_the_settings_wins_over_allowed_tools(self):
        skill, _ = read_frontmatter(SKILL)
        self.assertEqual(permission("Read", ".env", skill), "blocked")


if __name__ == "__main__":
    unittest.main()
