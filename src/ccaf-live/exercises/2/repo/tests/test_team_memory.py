"""The project's CLAUDE.md and commands reach everyone, personal ones only their owner, and two needs are enforced."""

import tempfile
import unittest
from pathlib import Path

from checks.team import TEAM
from checks.team_memory import STANDARDS, commands_for, enforced, fill, is_ignored, memory_at_launch, who_gets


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
        # On Mac, Linux or with Git Bash, any other exit code lets the commit through.
        for tool in ("Bash", "PowerShell"):
            self.assertRegex(before[f"{tool}(git commit *)"][1], "typecheck.*exit 2")

    def test_the_powershell_handler_is_written_for_powershell(self):
        shell, command = enforced()[1]["PowerShell(git commit *)"]
        self.assertEqual(shell, "powershell")  # else it runs in bash wherever Git Bash is installed
        self.assertNotIn(">&2", command)  # bash only: PowerShell can't parse it, so the hook fails whatever the typecheck says
        self.assertIn("-ne 0", command)  # also blocks when npm can't start and $LASTEXITCODE stays empty

    def test_a_project_command_reaches_every_team_member(self):
        for person in TEAM:
            found = commands_for(person)
            self.assertEqual({found[n][0] for n in ("ticket", "test-first")}, {"project"}, person)

    def test_a_personal_command_reaches_only_its_owner(self):
        self.assertEqual([p for p in TEAM if "diff-first" in commands_for(p)], ["alice"])
        self.assertEqual(commands_for("alice")["diff-first"][0], "user")

    def test_a_personal_command_wins_over_a_team_command_of_the_same_name(self):
        with tempfile.TemporaryDirectory() as homes:
            folder = Path(homes, "dana", ".claude", "commands")
            folder.mkdir(parents=True)
            (folder / "ticket.md").write_text("My own /ticket for $0.", encoding="utf-8")
            self.assertEqual(commands_for("dana", Path(homes))["ticket"][0], "user")
            self.assertEqual(commands_for("carla", Path(homes))["ticket"][0], "project")

    def test_arguments_count_from_zero(self):
        found = commands_for("carla")
        self.assertTrue(fill(found["test-first"][1], 'src/lib/nights.ts "one night too many"').startswith(
            "Fix this bug in src/lib/nights.ts: one night too many."))
        self.assertTrue(fill(found["ticket"][1], "PW-31").startswith("Get ticket PW-31 with"))
        self.assertNotIn("don't reach Claude", fill(found["ticket"][1], "PW-31"))  # the frontmatter and its comments stay out


if __name__ == "__main__":
    unittest.main()
