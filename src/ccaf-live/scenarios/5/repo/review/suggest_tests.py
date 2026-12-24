"""
Suggest tests the project doesn't have yet, and check them first.

Claude gets the code and the existing tests; code checks each idea.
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


def suggest_tests(file: str) -> list[dict]:
    # Step 4: Send the existing tests and fixtures along with the code.
    #   Why: Claude can then suggest only tests that are missing.
    #   - The standards come from shop/CLAUDE.md, which Claude Code
    #     loads because it runs in the shop's folder.
    code = as_text(FIRST_PUSH, python_files(FIRST_PUSH) + python_files(FIRST_PUSH, "tests"))
    prompt = f"{load_prompt('suggest_tests')} {file}"
    reply = ask(prompt, load_schema("tests"), "rerun/suggested_tests", stdin=code, cwd=FIRST_PUSH)
    return reply["structured_output"]["tests"]


def existing_names() -> set[str]:
    """Every function in the shop's tests folder: the tests and the fixtures."""
    code = "\n".join((FIRST_PUSH / file).read_text(encoding="utf-8") for file in python_files(FIRST_PUSH, "tests"))
    return {n.name for n in ast.walk(ast.parse(code)) if isinstance(n, ast.FunctionDef)}


def why_reject(test: dict, names: set[str]) -> str | None:
    # Step 5: Check each test in code before a person reads it.
    #   Why: a test that asserts nothing always passes, and proves nothing.
    #   - Valid Python, a new name, and an assertion.
    #   - Then run them: one that fails may have found a real bug.
    try:
        nodes = list(ast.walk(ast.parse(test["code"])))
    except SyntaxError:
        return "reject: not valid Python"
    if names & {n.name for n in nodes if isinstance(n, ast.FunctionDef)}:
        return "reject: a test with this name exists"
    raises = any(isinstance(n, ast.Attribute) and n.attr == "raises" for n in nodes)
    if not raises and not any(isinstance(n, ast.Assert) for n in nodes):
        return "reject: it checks nothing"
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
