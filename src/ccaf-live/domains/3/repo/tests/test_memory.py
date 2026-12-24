"""D3.1: what everybody needs is in git, each file loads when it should, and the newest developer gets every standard."""

import re
import unittest

from backend import store
from claude_code.files import PROJECT, home_of, imports, in_git, rule_paths, split_frontmatter
from claude_code.session import Session
from demo.first_day import A_TEST, NEW, OPENED, SENIOR
from memory import old_setup
from memory.who_gets_what import audit, missing, onboarding_gaps, start

HOMES = {who: home_of(who) for who in store.DEVELOPERS}
APP_FILES = [p.relative_to(PROJECT).as_posix() for p in sorted((PROJECT / "src").rglob("*"))
             if p.is_file() and p.suffix not in (".md", ".pyc")]


def rule(*paths: str, text: str = "- One rule.\n") -> str:
    return "---\npaths:\n" + "".join(f'  - "{p}"\n' for p in paths) + "---\n" + text


class NewSetUpTest(unittest.TestCase):
    def setUp(self):
        store.reset()
        self.repo = in_git()

    def test_every_developer_has_every_standard_for_every_file_of_the_app(self):
        for path in APP_FILES:
            for who in store.DEVELOPERS:
                with self.subTest(path=path, who=who):
                    session = start(who, self.repo, HOMES)
                    session.open_file(path)
                    self.assertEqual(missing(session, path), [])

    def test_a_new_developer_gets_nothing_from_a_home_folder(self):
        sam = start(NEW, self.repo, HOMES)
        for path in OPENED:
            sam.open_file(path)
        self.assertEqual([name for name in sam.names() if name.startswith("~")], [])

    def test_a_home_folder_holds_no_standard_and_no_standard_is_written_twice(self):
        for standard in (s["text"] for s in store.STANDARDS):
            places = [name for name, text in self.repo.items() if f"- {standard}" in text.splitlines()]
            self.assertEqual(len(places), 1, f"{standard} is in {places}")
            for who, home in HOMES.items():
                self.assertNotIn(standard, "".join(home.values()), who)

    def test_the_start_holds_only_what_every_file_needs(self):
        sam = start(NEW, self.repo, HOMES)
        self.assertEqual(sam.names(), ["CLAUDE.md", ".claude/CLAUDE.md", "docs/error-contract.md", "docs/commits.md"])
        self.assertEqual(len(missing(sam, A_TEST)), 6)  # the rules for tests and components wait until one is opened

    def test_every_import_and_every_path_in_the_instructions_leads_to_a_file(self):
        for name, text in self.repo.items():
            if name.endswith("CLAUDE.md") or name.startswith((".claude/", "docs/")):
                for target in imports(name, text):
                    self.assertIn(target, self.repo, name)
                for path in re.findall(r"`((?:src|infra|docs|memory|backend|claude_code)/[\w./-]*)`", text):
                    self.assertTrue((PROJECT / path).exists(), f"{name} names {path}")

    def test_the_onboarding_page_says_what_loads_and_the_check_sees_a_gap_in_either_direction(self):
        page = self.repo["docs/onboarding.md"]
        self.assertEqual(onboarding_gaps(page, start(NEW, self.repo, HOMES)), [])
        self.assertEqual(onboarding_gaps(page.replace("- `docs/commits.md`\n", ""), start(NEW, self.repo, HOMES)),
                         ["at the start: docs/commits.md is not on the page"])
        without = {name: text for name, text in self.repo.items() if name != ".claude/rules/api-handlers.md"}
        self.assertEqual(onboarding_gaps(page, start(NEW, without, HOMES)),
                         ["src/api/handlers/create_order.py: .claude/rules/api-handlers.md does not load"])


class OldSetUpTest(unittest.TestCase):
    def test_the_same_clone_gives_two_developers_different_standards(self):
        counts = audit([SENIOR, NEW], OPENED, old_setup.REPO, old_setup.HOMES)
        self.assertEqual([counts[path, SENIOR] for path in OPENED], [3, 3, 2, 0, 2])
        self.assertEqual([counts[path, NEW] for path in OPENED], [0, 0, 2, 0, 2])

    def test_an_import_from_a_home_folder_works_for_its_owner_only(self):
        setup = old_setup.with_import_from_home()
        for who, found in ((SENIOR, 3), (NEW, 0), ("tomas", 0)):
            session = start(who, *setup)
            self.assertEqual(session.not_there, [] if found else ["~/.claude/react-testing.md"])
            session.open_file(A_TEST)
            self.assertEqual(len(store.standards_for(A_TEST)) - len(missing(session, A_TEST)), found, who)


class SessionTest(unittest.TestCase):
    def test_a_folder_file_waits_for_its_folder_and_reaches_no_other(self):
        session = Session({"src/a/CLAUDE.md": "- A.\n"})
        self.assertEqual(session.open_file("src/b/x.py") + session.open_file("src/ab/x.py"), [])
        self.assertEqual([e["load_reason"] for e in session.open_file("src/a/deep/x.py")], ["nested_traversal"])
        self.assertEqual(session.open_file("src/a/y.py"), [])  # once is enough

    def test_a_rule_with_paths_reaches_a_folder_that_is_new(self):
        session = Session({".claude/rules/t.md": rule("**/*.test.tsx")})
        self.assertEqual(session.names(), [])
        self.assertEqual(session.open_file("src/gift-cards/new/Card.tsx"), [])
        self.assertEqual(len(session.open_file("src/gift-cards/new/Card.test.tsx")), 1)

    def test_the_levels_add_up_from_broad_to_narrow_and_none_replaces_another(self):
        session = Session({"CLAUDE.local.md": "- 5.\n", ".claude/CLAUDE.md": "- 3.\n", "~/.claude/CLAUDE.md": "- 1.\n",
                           ".claude/rules/r.md": "- 4.\n", "CLAUDE.md": "- 2.\n"})
        self.assertEqual(session.names(), ["~/.claude/CLAUDE.md", "CLAUDE.md", ".claude/CLAUDE.md", ".claude/rules/r.md",
                                           "CLAUDE.local.md"])
        self.assertLessEqual({"1.", "2.", "3.", "4.", "5."}, session.lines())

    def test_imports_go_four_hops_deep_and_a_circle_ends(self):
        chain = {"CLAUDE.md": "@docs/1.md\n"} | {f"docs/{n}.md": f"- {n}.\n@{n + 1}.md\n" for n in range(1, 7)}
        self.assertEqual(Session(chain).names(), ["CLAUDE.md", "docs/1.md", "docs/2.md", "docs/3.md", "docs/4.md"])
        circle = {"CLAUDE.md": "@a.md\n", "a.md": "@CLAUDE.md and @a.md\n"}
        self.assertEqual(Session(circle).names(), ["CLAUDE.md", "a.md"])

    def test_a_path_in_backticks_in_a_code_block_or_in_a_comment_is_no_import(self):
        text = "Write `@a.md` to import.\n```\n@b.md\n```\n<!-- @c.md -->\nMail sam@d.md or read @e.md\n"
        self.assertEqual(imports("CLAUDE.md", text), ["e.md"])

    def test_a_standard_in_a_comment_does_not_count(self):
        standard = store.STANDARDS[0]["text"]
        session = Session({"CLAUDE.md": f"<!--\n- {standard}\n-->\n# Standards\n"})
        self.assertIn(standard, missing(session, "src/shared/basket.ts"))

    def test_the_log_says_who_loaded_what_and_why(self):
        store.reset()
        start("mila", in_git(), HOMES).open_file("src/database/orders.py")
        entry = next(e for e in store.LOADED if e["file_path"] == "docs/migrations.md")
        self.assertEqual(entry, {"who": "mila", "file_path": "docs/migrations.md", "memory_type": "Project",
                                 "load_reason": "include", "trigger_file_path": "src/database/orders.py",
                                 "parent_file_path": "src/database/CLAUDE.md"})


class OddInputTest(unittest.TestCase):
    def test_one_file_has_one_answer_however_its_path_is_written(self):
        for path in ("src/api/webhooks/stock.py", "./src/api/webhooks/stock.py", "src\\api\\webhooks\\stock.py",
                     "src/api/handlers/../webhooks/stock.py"):
            session = start(NEW, in_git(), HOMES)
            self.assertEqual(len(session.open_file(path)), 2, path)
            self.assertEqual((len(store.standards_for(path)), missing(session, path)), (9, []), path)

    def test_no_path_and_an_unknown_name_are_errors_not_a_clean_answer(self):
        session = Session(in_git())
        for path in ("", "  ", None):
            self.assertRaises(ValueError, session.open_file, path)
            self.assertRaises(ValueError, store.standards_for, path)
        self.assertRaises(ValueError, store.standards_for, "../other-shop/src/x.py")
        self.assertRaises(ValueError, start, "Nadia", in_git(), HOMES)

    def test_a_file_outside_the_project_brings_in_nothing(self):
        session = Session(in_git())
        for path in ("../other/src/api/x.py", "/etc/x.test.ts", "~/notes/x.test.ts"):
            self.assertEqual(session.open_file(path), [])

    def test_a_pattern_without_quotes_is_an_error(self):
        with self.assertRaises(ValueError):
            rule_paths("---\npaths:\n  - **/*.test.ts\n---\n- One rule.\n")

    def test_paths_can_be_a_list_or_one_line(self):
        for paths in ('paths: ["src/**/*.py", "*.sql"]', 'paths: "src/**/*.py, *.sql"', 'paths:\n  - "src/**/*.py"\n  - "*.sql"'):
            text = f"---\n{paths}\n---\nText\n"
            self.assertEqual((rule_paths(text), split_frontmatter(text)[1]), (["src/**/*.py", "*.sql"], "Text\n"))
        self.assertEqual(rule_paths('---\npaths: "src/*.{ts,tsx}, *.sql"\n---\n'), ["src/*.{ts,tsx}", "*.sql"])


if __name__ == "__main__":
    unittest.main()
