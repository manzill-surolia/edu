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


#   Good practice: Add a check that every file gets exactly one rule, because Claude Code gives no error when a paths pattern matches nothing or two rules overlap.

#   Bad practice: Trusting the patterns without a check: a test added in a new folder such as src/jobs/ silently gets no rule, so the model writes it with no conventions.

# file_problem(): says what is wrong with the rules of one test file, or "" when it gets the one rule of its area.
#   def file_problem(...)    makes a function with this name; main() in
#                            checks/which_rules.py and problems() call it
#   file: str                input: the test file's path,
#                            "src/models/User.test.js"
#   text: str                input: what the test file says
#   rules: tuple[Rule, ...]  input: the rules of .claude/rules/,
#                            testing-api.md and the others
#   -> str                   returns the problem,
#                            "src/jobs/cleanUp.test.js: NO RULE", or ""
def file_problem(file: str, text: str, rules: tuple[Rule, ...]) -> str:
    # Step 6:

    # We take the names of the rules whose paths match this file, from rules_for(file, rules) (the brackets are a short for loop).
    #   rules_for(file, rules)  the rules whose patterns match the file
    #   rule.name for rule in   the name of each: "testing-database.md"
    #   [...]                   a new list of those names
    found = [rule.name for rule in rules_for(file, rules)]

    # If no rule matches, we return NO RULE: a test file that no rule's paths match gives no error in Claude Code, so this check has to say it.
    if not found:
        return f"{file}: NO RULE"

    # If more than one rule matches, we return their names joined with " and ": the rules overlap, and the model would get two sets.
    if len(found) > 1:
        return f"{file}: {' and '.join(found)}"

    # style_of(text) reads the area from the tools the test uses (BUILT_ON); if the one rule is not that area's rule, we return that it got the wrong one.
    #   style_of(text)       the area of the test: "database"
    #   f"testing-{...}.md"  that area's rule: "testing-database.md"
    #   found[0] != ...      True when the rule is another one
    if found[0] != f"testing-{style_of(text)}.md":
        return f"{file}: gets {found[0]}, but uses the tools of {style_of(text)}"

    # One rule, of its own area: there is nothing to report, so we return an empty text.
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
