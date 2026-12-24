"""A command reaches a teammate only from a file that git shares, and the typed words land where they should."""

import tempfile
import unittest
from pathlib import Path

from checks.config_files import git_ignore, hidden_by
from checks.discovery import PROJECT, Laptop, commands_on, menu, runs, who_starts
from checks.typed_text import files_added, may_use, prompt_for
from laptops.team import TEAM, after, before

TEAM_FILE = ".claude/commands/review.md"


class TeamTest(unittest.TestCase):
    """The case study's team, with the files of this project."""

    def setUp(self):
        self.ben = menu(after()[1])

    def test_a_command_in_a_home_folder_reaches_one_person(self):
        found = {one.person: runs(one, "review") for one in before()}
        self.assertEqual(found.pop("dana"), "~/.claude/commands/review.md")
        self.assertEqual(set(found.values()), {"no file, so Claude Code's own /code-review"})

    def test_a_command_in_the_repository_reaches_everybody(self):
        self.assertEqual({one.person: runs(one, "review") for one in after()}, dict.fromkeys(TEAM, TEAM_FILE))

    def test_an_old_copy_at_home_hides_the_teams_file_for_its_owner_only(self):
        found = {one.person: runs(one, "review") for one in after(dana_keeps_her_copy=True)}
        self.assertEqual(found.pop("dana"), "~/.claude/commands/review.md")
        self.assertEqual(set(found.values()), {TEAM_FILE})

    def test_ivys_own_command_stays_hers(self):
        self.assertEqual([one.person for one in after() if "plain-words" in menu(one)], ["ivy"])
        self.assertEqual(runs(after()[0], "plain-words"), "unknown command")

    def test_the_team_has_four_commands_and_no_note_became_a_fifth(self):
        self.assertEqual(sorted(self.ben), ["analyze-codebase", "commit-message", "review", "test:missing"])
        self.assertEqual([name for name, one in self.ben.items() if who_starts(one) == "only you"], ["commit-message"])

    def test_every_file_has_a_description_and_keeps_its_comments_from_claude(self):
        for name, one in self.ben.items():
            self.assertTrue(one.fields.get("description"), name)
            self.assertNotIn(f"/{name}:", one.text, name)  # the comment's first line

    def test_review_brings_both_standards_and_git_shares_them(self):
        files = files_added(prompt_for(self.ben["review"], "src/api/loans.ts"))
        self.assertEqual(files, [".claude/rules/api-conventions.md", ".claude/rules/testing.md"])
        self.assertFalse([name for name in files if hidden_by(git_ignore(PROJECT), name)])

    def test_review_cannot_edit_and_commit_message_may_read_the_diff(self):
        review, message = self.ben["review"], self.ben["commit-message"]
        for call in ("Edit(src/api/loans.ts)", "Write(notes.md)"):
            self.assertEqual(may_use(review, call), "blocked")
        self.assertEqual(may_use(review, "Bash(git diff HEAD)"), "your normal permission rules")  # Bash isn't locked
        self.assertEqual(may_use(message, "Bash(git diff --cached)"), "approved ahead of time")
        self.assertEqual(may_use(message, "Bash(git commit -m x)"), "your normal permission rules")  # no limit either


class OtherFoldersTest(unittest.TestCase):
    """The ways a command still gets lost or changes its name, each in a small project of its own."""

    def laptop(self, files: dict[str, str]) -> Laptop:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name).resolve()
        for name, text in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text, encoding="utf-8")
        return Laptop("ben", root / "home", root, git_ignore(root))

    def test_a_folder_that_git_ignores_reaches_nobody(self):
        for lines, found in ((".claude/", False), (".claude", False), ("*.md", False), (".claude/\n!.claude/commands/", False),
                             (".claude/*\n!.claude/commands/", True), (".claude/settings.local.json", True)):
            one = self.laptop({".gitignore": lines, ".claude/commands/ship-it.md": "Ship it."})
            self.assertEqual("ship-it" in menu(one), found, lines)

    def test_a_skill_runs_before_a_command_file_and_personal_before_project(self):
        both = {"home/.claude/skills/a/SKILL.md": "", ".claude/skills/a/SKILL.md": "", ".claude/commands/a.md": "",
                "home/.claude/commands/b.md": "", ".claude/skills/b/SKILL.md": "",
                "home/.claude/skills/c/SKILL.md": "", ".claude/commands/c.md": ""}
        one = self.laptop(both)
        self.assertEqual({name: runs(one, name) for name in "abc"}, {
            "a": "~/.claude/skills/a/SKILL.md", "b": ".claude/skills/b/SKILL.md", "c": "~/.claude/skills/c/SKILL.md"})

    def test_only_a_skill_can_set_its_name(self):
        one = self.laptop({".claude/commands/check.md": "---\nname: /other\n---\nCheck.",
                           ".claude/skills/map/SKILL.md": "---\nname: atlas\n---\nMap."})
        self.assertEqual(sorted(menu(one)), ["atlas", "check", "map"])

    def test_a_sub_folder_is_a_prefix_and_a_readme_becomes_a_command(self):
        one = self.laptop({".claude/commands/web/form/new.md": "", ".claude/commands/README.md": "# Our commands"})
        self.assertEqual(sorted(menu(one)), ["README", "web:form:new"])

    def test_fields_count_only_from_the_first_line_on(self):
        late, right = commands_on(self.laptop({".claude/commands/a.md": "\n---\ndescription: x\n---\nText\n",
                                               ".claude/commands/b.md": "---\ndescription: x\n---\nText\n"}))
        self.assertEqual((late.fields, right.fields), ({}, {"description": "x"}))
        self.assertIn("description: x", late.text)  # all of it goes to Claude as text

    def prompt(self, text: str, typed: str) -> str:
        return prompt_for(menu(self.laptop({".claude/commands/try.md": text}))["try"], typed)

    def test_positions_count_from_zero_and_an_empty_place_stays(self):
        self.assertEqual(self.prompt("$0|$1|$ARGUMENTS[1]|$ARGUMENTS", 'a "b c"'), 'a|b c|b c|a "b c"')
        self.assertEqual(self.prompt("$0|$1", "a"), "a|$1")

    def test_a_named_argument_without_a_word_becomes_empty(self):
        text = "---\narguments: [ticket, who]\n---\n$ticket|$who|$HOME"
        self.assertEqual(self.prompt(text, "LIB-42"), "LIB-42||$HOME\n")
        self.assertEqual(self.prompt("---\narguments: [ticket, who]\n---\nFor $who.", "LIB-42"), "For .\n")  # and no ARGUMENTS: line

    def test_words_that_no_placeholder_takes_go_at_the_end(self):
        self.assertEqual(self.prompt("Explain it.", "due dates"), "Explain it.\n\nARGUMENTS: due dates")
        self.assertEqual(self.prompt("Row $5.", "x"), "Row $5.\n\nARGUMENTS: x")
        self.assertEqual(self.prompt("Explain it.", ""), "Explain it.")

    def test_a_typed_placeholder_is_not_filled_in_again(self):
        self.assertEqual(self.prompt("Sum up $0", '"$ARGUMENTS and $0"'), "Sum up $ARGUMENTS and $0")
        self.assertEqual(self.prompt(r"\$0 costs $0", "5"), "$0 costs 5")

    def test_other_dollar_signs_stay_as_they_are(self):
        # Checked against Claude Code 2.1.357, which sends these texts.
        self.assertEqual(self.prompt(r"$1.00 $0x $_ $HOME \$1.00 | $0.", "a b"), "$1.00 $0x $_ $HOME $1.00 | a.")
        self.assertEqual(self.prompt(r"\\$0", "a"), r"\\a")  # two backslashes don't keep the dollar sign


if __name__ == "__main__":
    unittest.main()
