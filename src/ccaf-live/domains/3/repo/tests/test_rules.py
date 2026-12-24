"""D3.3: a rule loads for its kind of file and for nothing else, and the check sees every pattern that doesn't."""

import json
import re
import unittest

from backend import store
from claude_code.files import PROJECT, file_names, in_git, is_rule, rule_paths, split_frontmatter
from claude_code.globs import fits, matches
from claude_code.session import Session
from demo.moving_day import DRAFT, FIRST_TRIES, FORM_TEST, LATER, OPENED, TOPIC
from memory.who_gets_what import missing
from rules import old_setup
from rules.move_to_rules import CLAUDE_MD, at_start, carries, check, load_together, move, move_and_check

NOW = in_git()
FILES = file_names() + LATER
CODE = [path for path in FILES if path.startswith(("src/", "infra/")) and not path.endswith(".md")]
RULES = {name: rule_paths(text) for name, text in NOW.items() if is_rule(name)}
PART = {name: split_frontmatter(NOW[name])[1] for name in RULES}
BEFORE = old_setup.one_long_file(NOW)
API = ".claude/rules/api-handlers.md"

# Written by hand, not worked out from the patterns: what has to load for which file.
EXPECTED = {
    "src/components/BuyButton.tsx": {"react-components"},
    "src/components/BuyButton.test.tsx": {"react-components", "react-testing"},
    "src/shared/basket.ts": set(),
    "src/api/handlers/create_order.py": {"api-handlers", "database-queries"},
    "src/api/requirements.txt": set(),
    "src/database/orders.py": {"database-queries"},
    "src/database/migrations/001_orders.up.sql": {"database-queries"},
    "infra/main.tf": {"terraform"},
    "infra/database/main.tf": {"terraform"},
    "infra/staging.tfvars": {"terraform"},
    "infra/README.md": set(),
    "rules/move_to_rules.py": set(),
    "README.md": set(),
}


def loaded(repo: dict, path: str) -> set[str]:
    return {e["file_path"].rpartition("/")[2].removesuffix(".md") for e in Session(repo).open_file(path) if is_rule(e["file_path"])}


class RulesOfTodayTest(unittest.TestCase):
    def test_each_kind_of_file_brings_its_own_rules_and_no_others(self):
        for path, rules in EXPECTED.items():
            self.assertEqual(loaded(NOW, path), rules, path)

    def test_every_rule_is_right_for_every_file_of_today_and_of_next_month(self):
        for rule in RULES:
            result = check(NOW, rule, FILES)
            self.assertTrue(result.clean, (rule, result))
            self.assertTrue(set(result.loads_for) & set(LATER), rule)
        for path in CODE:
            self.assertEqual(missing(opened(NOW, path), path), [], path)

    def test_a_folder_file_would_not_reach_the_next_folder_and_the_rule_does(self):
        one_folder = {"src/components/CLAUDE.md": PART[".claude/rules/react-testing.md"]}
        new = "src/gift-cards/GiftCard.test.tsx"
        self.assertEqual(Session(one_folder).open_file(new), [])
        self.assertIn("react-testing", loaded(NOW, new))

    def test_the_hook_that_logs_the_rules_listens_for_the_reason_that_the_model_gives(self):
        group = json.loads((PROJECT / "rules/log-loaded-rules.json").read_text(encoding="utf-8"))["hooks"]["InstructionsLoaded"][0]
        events = Session(NOW).open_file(FORM_TEST)
        self.assertEqual({group["matcher"]}, {e["load_reason"] for e in events})
        self.assertIn("rules/loaded.jsonl", group["hooks"][0]["command"])
        self.assertNotIn("rules/loaded.jsonl", FILES)


def opened(repo: dict, path: str) -> Session:
    session = Session(repo)
    session.open_file(path)
    return session


class BeforeTest(unittest.TestCase):
    def test_one_long_file_lacks_nothing_and_carries_everything(self):
        for path in CODE:
            self.assertEqual(missing(opened(BEFORE, path), path), [], path)
        for path in OPENED:
            (before, its_own), (now, still) = carries(BEFORE, path), carries(NOW, path)
            self.assertEqual((its_own, still), (len(store.standards_for(path)),) * 2)
            self.assertLess(now, before)

    def test_no_quick_repair_makes_the_start_smaller(self):
        repairs = old_setup.quick_repairs(NOW)
        self.assertEqual(len(repairs), 3)
        for name, repo in repairs.items():
            self.assertEqual(at_start(repo), at_start(BEFORE), name)
            self.assertEqual(sum(map(is_rule, Session(repo).names())), len(RULES), name)
        self.assertLess(at_start(NOW), at_start(BEFORE))

    def test_a_copy_in_claude_md_hides_a_pattern_that_matches_nothing(self):
        moved = move(BEFORE, PART[API], API, ["src/api/*.py"])
        self.assertTrue(check(moved, API, FILES).lack_it)
        hidden = check(old_setup.with_a_copy(moved, BEFORE), API, FILES)
        self.assertEqual((hidden.lack_it, hidden.no_use, hidden.loads_for), ([], [], []))
        self.assertFalse(hidden.clean)  # because the rule loads for no file at all


class MoveTest(unittest.TestCase):
    def test_part_by_part_the_long_file_becomes_the_set_up_of_today(self):
        self.assertEqual(set(FIRST_TRIES), set(RULES))
        repo = BEFORE
        for rule in FIRST_TRIES:
            repo, result = move_and_check(repo, PART[rule], rule, RULES[rule], FILES)
            self.assertTrue(result.clean, rule)
            for standard in store.STANDARDS:  # at no moment is one lost or written twice
                self.assertEqual("".join(repo.values()).count(f"- {standard['text']}\n"), 1, standard["text"])
        self.assertEqual(repo[CLAUDE_MD], NOW[CLAUDE_MD])
        self.assertEqual({rule: (rule_paths(repo[rule]), split_frontmatter(repo[rule])[1]) for rule in RULES},
                         {rule: (RULES[rule], PART[rule]) for rule in RULES})

    def test_a_wrong_pattern_changes_nothing_and_the_check_names_the_files(self):
        found = {}
        for rule, tries in FIRST_TRIES.items():
            for paths in tries:
                repo, result = move_and_check(BEFORE, PART[rule], rule, paths, FILES)
                self.assertIs(repo, BEFORE, paths)
                found[paths[0]] = result.lack_it, result.no_use
        self.assertEqual(found["src/{checkout,components,orders,shared,signin}/**/*.test.*"], (["src/gift-cards/GiftCard.test.tsx"], []))
        self.assertEqual(found["src/api/*.py"], (check(NOW, API, FILES).loads_for, []))
        self.assertEqual(found["src/**/*.py"], ([], ["src/database/orders.py", "src/database/repository.py", "src/database/stock.py"]))

    def test_more_patterns_that_look_right(self):
        for paths, lack, no_use in (
            (["src/api/handlers/*.py", "src/api/webhooks/*.py"], "src/api/refunds/refund.py", None),
            (["api/handlers/*.py"], "src/api/webhooks/stock.py", None),  # a pattern starts from the project's folder
            (["./src/api/**/*.py"], "src/api/webhooks/stock.py", None),
            (["*.py"], None, "tests/test_rules.py"),
            (["src/api"], None, "src/api/README.md"),  # all of the folder, not only its Python
            (["src/api/**/*.py", "docs/**"], None, "docs/commits.md"),  # one wrong line beside a right one
        ):
            result = move_and_check(BEFORE, PART[API], API, paths, FILES)[1]
            self.assertEqual((lack in result.lack_it, no_use in result.no_use), (lack is not None, no_use is not None), paths)

    def test_what_would_lose_a_text_or_check_nothing_is_an_error(self):
        part = PART[API]
        for repo, text, rule, paths in (
            (BEFORE, part, API, []),
            (BEFORE, part, API, [" "]),
            (BEFORE, part, API, [None]),
            (BEFORE, "# No such part\n", API, ["*.py"]),
            (BEFORE, "", API, ["*.py"]),
            (NOW, part, API, ["*.py"]),  # it has moved already
            (BEFORE | {API: "- Another rule.\n"}, part, API, ["*.py"]),  # would replace a rule
            (BEFORE, part, "docs/api.md", ["*.py"]),  # nobody loads a rule from there
            (BEFORE, part, ".claude/rules/api.txt", ["*.py"]),
        ):
            with self.assertRaises(ValueError, msg=(rule, paths)):
                move(repo, text, rule, paths)
        with self.assertRaises(ValueError):
            check({API: "---\npaths:\n  - \"src/api/**/*.py\"\n---\n- Write good code.\n"}, API, FILES)
        self.assertFalse(check(NOW, API, []).clean)


class RulesThatMeetTest(unittest.TestCase):
    def test_both_rules_load_whichever_pattern_is_narrower(self):
        for wide, narrow in (("a", "b"), ("b", "a")):
            rules = {f".claude/rules/{wide}.md": '---\npaths: "**/*.test.tsx"\n---\n- Wide.\n',
                     f".claude/rules/{narrow}.md": '---\npaths: "src/checkout/*.test.tsx"\n---\n- Narrow.\n'}
            self.assertLessEqual({"Wide.", "Narrow."}, opened(rules, FORM_TEST).lines())

    def test_an_exception_for_one_folder_stands_beside_the_standard(self):
        lines = [line for line in opened(NOW | DRAFT, FORM_TEST).lines() if TOPIC in line]
        self.assertEqual(len(lines), 2)
        self.assertEqual(len([line for line in opened(NOW, FORM_TEST).lines() if TOPIC in line]), 1)

    def test_the_list_names_every_pair_that_meets(self):
        meet = {tuple(name.rpartition("/")[2] for name in rules): paths for rules, paths in load_together(NOW, FILES).items()}
        self.assertIn("src/components/BuyButton.test.tsx", meet["react-components.md", "react-testing.md"])
        self.assertIn("src/api/handlers/create_order.py", meet["api-handlers.md", "database-queries.md"])
        self.assertNotIn("src/components/BuyButton.tsx", sum(meet.values(), []))


class PatternTest(unittest.TestCase):
    def test_the_table_in_the_readme_is_true(self):
        rows = re.findall(r"^\| `([^`]+)` \| `([^`]+)` \| `([^`]+)` \|", NOW["rules/README.md"], re.M)
        self.assertGreaterEqual(len(rows), 8)
        for pattern, yes, no in rows:
            self.assertTrue(fits([pattern], yes), (pattern, yes))
            self.assertFalse(fits([pattern], no), (pattern, no))

    def test_the_model_answers_like_the_real_claude_code(self):
        # Tried with rules in this project and Claude Code 2.1.357: for which of these files did each pattern load its rule?
        a, b, c, d = files = ["src/api/handlers/create_order.py", "src/api/requirements.txt", "src/components/BuyButton.tsx", "infra/database/main.tf"]
        for pattern, loads in {
            "src/api/*.py": [], "src/api/*": [a, b], "src/api": [a, b], "src/api/": [a, b], "src/api/**": [a, b], "api": [a, b], "/api": [],
            "api/handlers": [], "handlers": [a], "src/**/handlers": [a], "src/**/handlers/*.py": [a], "**/api/**": [a, b], "src/*": [a, b, c],
            "/src": [a, b, c], "sr": [], "create_order.py": [a], "src/api/**/*.PY": [a], "./src/api/**/*.py": [], "infra/*": [d], "infra": [d], "*": files,
        }.items():
            self.assertEqual([path for path in files if fits([pattern], path)], loads, pattern)

    def test_a_pattern_that_the_model_does_not_know_is_an_error(self):
        for pattern in ("!src/api/docs/**", "photos [2024/**"):
            self.assertRaises(ValueError, matches, pattern, "src/api/x.py")
            self.assertRaises(ValueError, fits, [pattern], "src/api/x.py")


if __name__ == "__main__":
    unittest.main()
