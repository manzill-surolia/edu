"""
Suggest tests the project doesn't have yet, and check them first.

Claude generates test cases from the code and the existing tests.
  - Code checks each one before a person reads it.
  - review/rerun.py calls show_suggestions() at the end of its run.

Run:
  python -m review.suggest_tests          saved reply, no key needed
  python -m review.suggest_tests --live   one real `claude -p` run
"""

from __future__ import annotations

import ast

from claude_env import LIVE
from explain import explained
from review.headless import ask
from review.sources import FIRST_PUSH, as_text, python_files
from runner.claude_cli import SOURCE, load_prompt, load_schema, note


# Asks Claude for new tests for one file, showing it the tests the shop already has.
# Called as suggest_tests("shop/cart.py") in show_suggestions() below and in tests/test_suggest_tests.py.
# By hand it is one headless run: claude -p "<prompt>" --output-format json --json-schema '<schema>'.
def suggest_tests(file: str) -> list[dict]:
    # Step 4: Provide existing test files in context so test generation avoids suggesting duplicate scenarios.
    #
    #   Asked for tests with only the code, Claude may well suggest a test for the full price without a code, which tests/test_cart.py already has. Shown the existing tests and the conftest.py fixture, it can suggest only what is missing, and shop/CLAUDE.md gives it the team's testing standards: what is worth testing, and the cart_items fixture to use.
    #
    #   Good practice: Give Claude the existing tests and fixtures when you ask for new tests, because it only knows what is in its context and can't skip tests it never saw.
    #   Bad practice: Asking for tests with only the code: Claude is likely to suggest tests you already have, and someone has to spot and delete the repeats by hand.
    #
    #   So suggest_tests(file) sends the shop's code and its tests on stdin, names the file to test, and starts the run in shop/first_push/, so Claude Code loads shop/CLAUDE.md: ask(prompt, schema, replay, stdin, cwd).
    # as_text(FIRST_PUSH, ...) puts the shop's files and the files of its tests folder, tests and fixtures, on stdin.
    code = as_text(FIRST_PUSH, python_files(FIRST_PUSH) + python_files(FIRST_PUSH, "tests"))
    # The file to test goes after "File to test:", the last words of prompts/suggest_tests.md.
    prompt = f"{load_prompt('suggest_tests')} {file}"
    # cwd=FIRST_PUSH makes Claude Code load shop/CLAUDE.md, with its testing standards and the cart_items fixture.
    reply = ask(prompt, load_schema("tests"), "rerun/suggested_tests", stdin=code, cwd=FIRST_PUSH)
    # Each suggested test has a name, the behaviour it covers and its code, as schemas/tests.json requires.
    return reply["structured_output"]["tests"]


def existing_names() -> set[str]:
    """Every function in the shop's tests folder: the tests and the fixtures."""
    code = "\n".join((FIRST_PUSH / file).read_text(encoding="utf-8") for file in python_files(FIRST_PUSH, "tests"))
    return {n.name for n in ast.walk(ast.parse(code)) if isinstance(n, ast.FunctionDef)}


def why_reject(test: dict, names: set[str]) -> str | None:
    # Step 5: Reduce low-value test output: check each suggested test in code before a person reads it.
    #
    #   Some suggested tests look useful and add nothing. A test that asserts nothing always passes, so it proves nothing, and one named like an existing test would clash with it. Code can catch both for certain, and code that is not even valid Python, before anyone spends time reading them.
    #
    #   Good practice: Check Claude's generated tests in code before a person reads them: valid Python, a name not already used, and at least one assert or pytest.raises.
    #   Bad practice: Passing every suggested test straight to people: one that asserts nothing always passes, so it looks like coverage and proves nothing.
    #
    #   So why_reject(test, names) gives the reason to reject a test, or None to keep it; names comes from existing_names(), every function in the tests folder.
    # ast.parse(test["code"]) fails on code that is not valid Python, so such a test is rejected first.
    try:
        nodes = list(ast.walk(ast.parse(test["code"])))
    except SyntaxError:
        return "reject: not valid Python"
    # A function name already in the tests folder, a test or a fixture, means a duplicate.
    if names & {n.name for n in nodes if isinstance(n, ast.FunctionDef)}:
        return "reject: a test with this name exists"
    # pytest.raises counts as a check, and so does an assert; a test with neither checks nothing.
    raises = any(isinstance(n, ast.Attribute) and n.attr == "raises" for n in nodes)
    if not raises and not any(isinstance(n, ast.Assert) for n in nodes):
        return "reject: it checks nothing"
    # A test that passes all three checks is kept. Running it comes next: one that fails may have found a real bug.
    return None


def show_suggestions() -> None:
    say = explained({
        4: "Now test ideas. Claude gets the existing tests, to avoid repeats, and the team's standards on what's worth testing.",
        5: "Code checks each test before a person reads it. One that asserts nothing always passes, so it would prove nothing.",
    })
    names, tests = existing_names(), suggest_tests("shop/cart.py")
    old = [name for name in names if name.startswith("test_")]
    say(f"[4] {len(old)} existing tests sent, {len(tests)} suggested ({SOURCE})")
    for t in tests:
        say(f"[5] {t['name']}")
        note(t["covers"])
        note(f"-> {why_reject(t, names) or 'keep'}")
    if not LIVE:
        note("Both kept tests fail on shop/first_push/, where they catch real bugs, and pass on "
             "shop/second_push/. shop/README.md shows how to try it.")


if __name__ == "__main__":
    show_suggestions()
