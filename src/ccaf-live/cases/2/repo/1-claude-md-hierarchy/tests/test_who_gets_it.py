"""C2.1: a team standard reaches a teammate only from a file that is in git and that loads for the work at hand."""

import tempfile
import unittest
from pathlib import Path

from audit.memory_loader import PROJECT, Machine, at_launch, clone, load, on_open, split_rule, visible
from audit.standards import PERSONAL, by_topic, bullets, check_move, team_standards, who_gets
from demo.ticket import OPENED, SHORTCUT
from machines.team import HOMES, LEAD_BEFORE, TEAM, after, before

STANDARDS = team_standards(LEAD_BEFORE)
RULE = '---\npaths: ["src/api/**/*"]\n---\n# API handlers\n- Check the input.\n'


def names(files: list) -> list[str]:
    return [one.name for one in files]


class TeamTest(unittest.TestCase):
    """The case study's team, with the files of this project."""

    def test_before_the_fix_only_the_lead_has_the_standards(self):
        for one in who_gets(STANDARDS, before()):
            self.assertEqual(one.people, ["lead"], one.topic)

    def test_after_the_fix_all_eight_have_every_standard(self):
        for one in who_gets(STANDARDS, after()):
            self.assertEqual(one.people, list(TEAM), one.topic)

    def test_the_move_lost_nothing_and_left_nothing_behind(self):
        move = check_move(STANDARDS, after())
        self.assertEqual((move.lost, move.twice, move.at_home, move.not_in_git), ([], [], [], []))
        self.assertEqual(move.now_in["Tests"], [".claude/rules/testing.md"])

    def test_personal_taste_stays_personal(self):
        taste = set(by_topic(visible(LEAD_BEFORE))[PERSONAL])
        having = [m.name for m in after() if taste & bullets(at_launch(m))]
        self.assertEqual(having, ["lead"])

    def test_the_levels_add_up_and_the_personal_file_comes_first(self):
        lead, ben = after()[0], after()[2]
        self.assertEqual(names(at_launch(lead)), ["~/.claude/CLAUDE.md", ".claude/CLAUDE.md"])
        self.assertEqual(names(at_launch(ben)), [".claude/CLAUDE.md"])

    def test_an_import_from_a_home_folder_finds_each_persons_own_file(self):
        found = {m.name: bullets(load(m, SHORTCUT)) for m in before()}
        everything = {line for lines in STANDARDS.values() for line in lines}
        self.assertEqual([name for name, lines in found.items() if everything <= lines], ["lead"])
        self.assertEqual(names(load(before()[1], SHORTCUT)), ["demo/shortcut.md", "~/.claude/CLAUDE.md"])  # Ana's own
        self.assertEqual(names(load(before()[2], SHORTCUT)), ["demo/shortcut.md"])  # Ben has no such file

    def test_the_test_rule_follows_every_test_file_into_any_folder(self):
        ben = after()[2]
        tests = [name for name in ben.repo.files("src") if ".test." in name or ".spec." in name]
        self.assertEqual(len(tests), 3)
        for name in [*tests, "src/a/new/folder/Button.test.tsx"]:
            self.assertIn(".claude/rules/testing.md", names(on_open(ben, name)), name)
        self.assertEqual(on_open(ben, "src/components/UserCard.tsx"), [])

    def test_a_test_in_the_api_folder_gets_both_rules(self):
        self.assertEqual(names(on_open(after()[2], "src/api/users.spec.js")),
                         [".claude/rules/api-conventions.md", ".claude/rules/testing.md"])

    def test_a_folder_file_waits_for_work_in_its_folder(self):
        ben = after()[2]
        self.assertNotIn("src/reports/CLAUDE.md", names(at_launch(ben)))
        self.assertEqual(names(on_open(ben, "src/reports/monthly.ts")), ["src/reports/CLAUDE.md"])
        self.assertNotIn("src/reports/CLAUDE.md", [n for f in OPENED for n in names(on_open(ben, f))])


class OtherProjectsTest(unittest.TestCase):
    """The ways a standard still gets lost, each in a small project of its own."""

    def team(self, files: dict[str, str]) -> list[Machine]:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name).resolve()
        for name, text in {"src/api/users.js": "", "src/web/card.tsx": "", **files}.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text, encoding="utf-8")
        return [Machine(person, root / "homes" / person, clone(root)) for person in ("lead", "ben")]

    def reach(self, files: dict[str, str]):
        return who_gets({"API handlers": ["Check the input."]}, self.team(files))[0]

    def test_a_rule_that_git_ignores_reaches_nobody(self):
        team = self.team({".gitignore": ".claude/\n", ".claude/rules/api.md": RULE})
        self.assertEqual(who_gets({"API handlers": ["Check the input."]}, team)[0].people, [])
        self.assertEqual(check_move({"API handlers": ["Check the input."]}, team).not_in_git, [".claude/rules/api.md"])

    def test_git_takes_nothing_back_out_of_an_ignored_folder(self):
        whole_folder = {".gitignore": ".claude/\n!.claude/rules/\n", ".claude/rules/api.md": RULE}
        self.assertEqual(self.reach(whole_folder).people, [])
        self.assertEqual(self.reach(whole_folder | {".gitignore": ".claude/*\n!.claude/rules/\n"}).people, ["lead", "ben"])

    def test_a_personal_note_file_for_the_project_reaches_no_teammate(self):
        note = {".gitignore": "CLAUDE.local.md\n", "CLAUDE.local.md": "- Check the input.\n"}
        self.assertEqual(self.reach(note).people, [])

    def test_a_rule_whose_paths_match_no_file_reaches_nobody(self):
        self.assertEqual(self.reach({".claude/rules/api.md": RULE.replace("src/api", "src/apis")}).people, [])

    def test_a_wrong_field_name_makes_the_rule_load_in_every_session(self):
        one = self.reach({".claude/rules/api.md": RULE.replace("paths:", "globs:")})
        self.assertEqual((one.people, one.brought_by), (["lead", "ben"], []))  # everybody, from the start

    def test_the_move_check_finds_lost_doubled_and_left_behind_lines(self):
        team = self.team({"CLAUDE.md": "# Tests\n- One.\n- Two.\n", "src/web/CLAUDE.md": "- Two.\n",
                          "homes/ben/.claude/rules/mine.md": '---\npaths: ["*.js"]\n---\n- One.\n'})
        move = check_move({"Tests": ["One.", "Two.", "Three."]}, team)
        self.assertEqual((move.lost, move.twice, move.at_home), (["Three."], ["Two."], ["ben"]))

    def test_the_ways_to_write_paths(self):
        for front in ('paths: ["src/**/*.{ts,tsx}", "*.md"]', 'paths:\n  - "src/**/*.{ts,tsx}"  # the app\n  - "*.md"',
                      "paths: src/**/*.{ts,tsx}, *.md", 'paths: [\n  "src/**/*.{ts,tsx}",\n  "*.md"\n]'):
            self.assertEqual(split_rule(f"---\n{front}\n---\nText\n"), (["src/**/*.{ts,tsx}", "*.md"], "Text\n"), front)
        with self.assertRaises(ValueError):  # no quotes: real Claude Code doesn't use this as a pattern
            split_rule("---\npaths:\n  - **/*.tsx\n---\nText\n")

    def test_what_claude_never_sees_does_not_count(self):
        code = "```html\n<!-- kept: it is code -->\n```\n"
        team = self.team({"CLAUDE.md": f"<!--\n- A note for people.\n-->\n- A rule.\n\n{code}"})
        text = at_launch(team[0])[0].text
        self.assertNotIn("A note for people", text)
        self.assertIn("kept: it is code", text)
        self.assertEqual(bullets(at_launch(team[0])), {"A rule."})

    def test_imports_stop_at_a_loop_in_backticks_and_outside_the_project(self):
        team = self.team({"CLAUDE.md": "@docs/a.md and `@docs/b.md` and @/etc/hosts\n",
                          "docs/a.md": "@../CLAUDE.md\n- A.\n", "docs/b.md": "- B.\n"})
        self.assertEqual(names(at_launch(team[0])), ["CLAUDE.md", "docs/a.md"])

    def test_a_list_without_bullets_is_refused(self):
        file = self.team({"CLAUDE.md": "# Tests\nPlease write good tests.\n"})[0].repo.root / "CLAUDE.md"
        with self.assertRaises(ValueError):  # an audit of nothing would say that all is well
            team_standards(file)


if __name__ == "__main__":
    unittest.main()
