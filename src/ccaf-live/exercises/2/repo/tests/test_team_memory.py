"""E2.1: the project's CLAUDE.md reaches everyone, a personal one only its owner, and two needs are enforced."""

import unittest

from checks.team import TEAM
from checks.team_memory import STANDARDS, enforced, is_ignored, memory_at_launch, who_gets


class TeamMemoryTest(unittest.TestCase):
    def setUp(self):
        self.memory = {person: memory_at_launch(person) for person in TEAM}

    def test_every_standard_reaches_every_person(self):
        for phrase in (p for phrases in STANDARDS.values() for p in phrases):
            self.assertEqual(who_gets(phrase, self.memory), TEAM, phrase)

    def test_the_personal_file_is_added_not_replaced(self):
        self.assertEqual([level for level, _, _ in self.memory["alice"]], ["user", "project"])
        self.assertEqual([level for level, _, _ in self.memory["carla"]], ["project"])

    def test_a_personal_line_reaches_only_its_owner(self):
        self.assertEqual(who_gets("Show the diff first", self.memory), ["alice"])

    def test_comments_for_people_are_not_sent(self):
        text = self.memory["carla"][0][2]
        self.assertNotIn("<!--", text)
        self.assertIn("## Coding standards", text)

    def test_a_gitignore_line_that_hides_the_shared_file_is_found(self):
        for line in ("CLAUDE.md", "/CLAUDE.md", "**/CLAUDE.md", "*.md"):
            self.assertTrue(is_ignored("CLAUDE.md", f".env\n{line}\n"), line)
        for lines in ("CLAUDE.local.md", "# CLAUDE.md", "*.md\n!CLAUDE.md"):
            self.assertFalse(is_ignored("CLAUDE.md", lines), lines)

    def test_a_deny_rule_and_a_hook_enforce_what_a_request_cannot(self):
        denied, before = enforced()
        self.assertIn("Read(./.env)", denied)
        for shell in ("Bash", "PowerShell"):
            self.assertRegex(before[f"{shell}(git commit *)"], "typecheck.*exit 2")  # any other exit code lets the commit through


if __name__ == "__main__":
    unittest.main()
