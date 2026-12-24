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
    # Step 6: Check each test file: one rule, and the rule of its own area.
    #   Why: a gap or an overlap in the patterns is silent in Claude Code.
    #   - Compare the rule the path brings with the tools the test uses.
    #   - The two don't depend on each other.
    found = [rule.name for rule in rules_for(file, rules)]
    if len(found) != 1:
        return f"{file}: {'NO RULE' if not found else ' and '.join(found)}"
    if found[0] != f"testing-{style_of(text)}.md":
        return f"{file}: gets {found[0]}, but uses the tools of {style_of(text)}"
    return ""


def pattern_problems(files: dict[str, str], rules: tuple[Rule, ...]) -> list[str]:
    """Rules that load in every session, and patterns that match no test file, for example after a folder was renamed."""
    return [f"{rule.name}: no paths, so it loads in every session" for rule in rules if not rule.paths] + [
        f"{rule.name}: {pattern} matches no test file"
        for rule in rules for pattern in rule.paths if not any(matches(pattern, file) for file in files)]


def problems(files: dict[str, str], rules: tuple[Rule, ...]) -> list[str]:
    return [p for file, text in files.items() if (p := file_problem(file, text, rules))] + pattern_problems(files, rules)
