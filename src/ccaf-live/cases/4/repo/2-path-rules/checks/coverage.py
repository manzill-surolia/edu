"""
The check for the patterns: each test file gets its own area's rule.

A path rule that matches nothing, or too much, is no error in Claude Code.
  - tests/test_which_rules.py runs this check on the project.
  - So a test in a folder no rule knows makes the tests fail.
"""

from __future__ import annotations

import re
from pathlib import Path

from checks.rule_loader import PROJECT, Rule, matches, rules_for

# What the tests of an area are built on.
# It is read from the test file, not from its path, so it can tell whether the
#   rule that the path brings in is the right one.
# It also finds a test that was written in the style of another area.
BUILT_ON = {"frontend": "@testing-library/react", "api": "supertest", "database": "sequelize.sync("}

# What Jest runs as a test.
# Wider than the patterns of the rules on purpose, so that a users.spec.js
#   can't hide.
TEST_FILE = re.compile(r"(/__tests__/.*|(/|\.)(test|spec))\.[cm]?[jt]sx?$")


def find_tests(root: Path = PROJECT) -> dict[str, str]:
    """Every test file below src/: {path: text}."""
    paths = {path.relative_to(root).as_posix(): path for path in sorted((root / "src").rglob("*")) if path.is_file()}
    return {name: path.read_text(encoding="utf-8") for name, path in paths.items() if TEST_FILE.search(name)}


def style_of(text: str) -> str:
    """The area whose tools a test file uses: "api", "api and frontend" for a mix, "no area" for none."""
    return " and ".join(sorted(area for area, sign in BUILT_ON.items() if sign in text)) or "no area"


def file_problem(file: str, text: str, rules: tuple[Rule, ...]) -> str:
    """What is wrong with the rules of one test file, or "" when it gets the one rule of its area."""
    # Step 6: Check that each test file gets exactly one convention set wherever it sits.
    #
    #   Claude Code gives no error when a pattern matches nothing, or matches too much. If someone adds tests in src/jobs/, no rule loads for them; if two rules match one file, Claude is back to choosing between two sets. Nobody would notice.
    #
    #   Good practice: Add a check that every file gets exactly one rule, because Claude Code gives no error when a paths pattern matches nothing or two rules overlap.
    #   Bad practice: Trusting the patterns without a check: a test added in a new folder such as src/jobs/ silently gets no rule, so Claude writes it with no conventions.
    #
    #   So a check compares two things that don't depend on each other, the rule the path brings in and the tools the test is built on: file_problem(file, text, rules) does it for one test file.
    # rules_for(file, rules) gives the rules that the path of this test file brings in.
    found = [rule.name for rule in rules_for(file, rules)]
    # None, or more than one, is a problem: NO RULE, or the names of the rules that overlap.
    if len(found) != 1:
        return f"{file}: {'NO RULE' if not found else ' and '.join(found)}"
    # style_of(text) reads the area from the tools the test uses (BUILT_ON), so a rule of the wrong area shows up too.
    if found[0] != f"testing-{style_of(text)}.md":
        return f"{file}: gets {found[0]}, but uses the tools of {style_of(text)}"
    # One rule, of its own area: nothing to report.
    return ""


def pattern_problems(files: dict[str, str], rules: tuple[Rule, ...]) -> list[str]:
    """Rules that load in every session, and patterns that match no test file, for example after a folder was renamed."""
    # First each rule without paths: it loads in every session.
    found = [f"{rule.name}: no paths, so it loads in every session" for rule in rules if not rule.paths]
    # Then each paths pattern of each rule for which matches() is true for no file at all.
    for rule in rules:
        for pattern in rule.paths:
            if not any(matches(pattern, file) for file in files):
                found.append(f"{rule.name}: {pattern} matches no test file")
    return found


def problems(files: dict[str, str], rules: tuple[Rule, ...]) -> list[str]:
    return [p for file, text in files.items() if (p := file_problem(file, text, rules))] + pattern_problems(files, rules)
