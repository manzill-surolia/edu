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


#   Good practice: Give the model the existing tests and fixtures when you ask for new tests, because it only knows what is in its context and can't skip tests it never saw.

#   Bad practice: Asking for tests with only the code: the model is likely to suggest tests you already have, and someone has to spot and delete the repeats by hand.

# suggest_tests(): in one headless claude -p run, asks for new tests for one file, showing the tests the shop already has.
#   def suggest_tests(...)  makes a function with this name;
#                           show_suggestions() runs it
#   file: str               input: the file to test, "shop/cart.py"
#   -> list[dict]           returns the suggested tests, one dict each:
#                           {"name": "test_...", "covers": ..., "code": ...}
def suggest_tests(file: str) -> list[dict]:
    # Step 4:

    # python_files(FIRST_PUSH) lists the shop's files of the first push: ["shop/cart.py", ...].
    shop_files = python_files(FIRST_PUSH)

    # python_files(FIRST_PUSH, "tests") lists its tests and fixtures, so the model can leave out tests that exist.
    test_files = python_files(FIRST_PUSH, "tests")

    # as_text() puts the shop's files, then the tests (+ joins the two lists), into one text, each file under its name.
    code = as_text(FIRST_PUSH, shop_files + test_files)

    # The file to test goes after "File to test:", the last words of prompts/suggest_tests.md.
    prompt = f"{load_prompt('suggest_tests')} {file}"

    # load_schema("tests") reads schemas/tests.json, the shape every suggested test must have.
    schema = load_schema("tests")

    # cwd=FIRST_PUSH makes Claude Code load shop/CLAUDE.md, with its testing standards and the cart_items fixture.
    reply = ask(prompt, schema, "rerun/suggested_tests", stdin=code, cwd=FIRST_PUSH)

    # Each suggested test has a name, the behaviour it covers and its code, as schemas/tests.json requires.
    return reply["structured_output"]["tests"]


def existing_names() -> set[str]:
    """Every function in the shop's tests folder: the tests and the fixtures."""
    code = "\n".join((FIRST_PUSH / file).read_text(encoding="utf-8") for file in python_files(FIRST_PUSH, "tests"))
    return {n.name for n in ast.walk(ast.parse(code)) if isinstance(n, ast.FunctionDef)}


#   Good practice: Check the model's generated tests in code before a person reads them: valid Python, a name not already used, and at least one assert or pytest.raises.

#   Bad practice: Passing every suggested test straight to people: one that asserts nothing always passes, so it looks like coverage and proves nothing.

# why_reject(): checks one suggested test in code, and returns the reason to reject it, or None to keep it.
#   def why_reject(...)  makes a function with this name;
#                        show_suggestions() runs it
#   test: dict           input: one suggested test, with its "code":
#                        {"name": "test_total_without_code", ...}
#   names: set[str]      input: every function in the tests folder,
#                        {"cart_items", "test_total_without_code", ...}
#   -> str | None        returns the reason, "reject: it checks
#                        nothing", or None to keep the test
def why_reject(test: dict, names: set[str]) -> str | None:
    # Step 5:

    # ast.parse() reads the test's code into a tree; if it raises a SyntaxError, we reject the test as not valid Python.
    try:
        tree = ast.parse(test["code"])
    except SyntaxError:
        return "reject: not valid Python"

    # ast.walk() goes through every part of the tree, and list() keeps them all in nodes.
    nodes = list(ast.walk(tree))

    # We start an empty set for the names of the functions the test defines.
    defined = set()

    # We go through every part of the test's code.
    for n in nodes:
        # If the part is a function (ast.FunctionDef), we add its name to defined.
        if isinstance(n, ast.FunctionDef):
            defined.add(n.name)

    # A function name already in names, a test or a fixture of the tests folder, means a duplicate (`&` keeps what is in both sets).
    if names & defined:
        return "reject: a test with this name exists"

    # raises starts False: no pytest.raises found yet.
    raises = False

    # We go through every part of the test's code.
    for n in nodes:
        # pytest.raises counts as a check, so we look for an attribute (ast.Attribute) named "raises".
        if isinstance(n, ast.Attribute) and n.attr == "raises":
            # We found one, so raises becomes True.
            raises = True

            # One is enough, so we stop looking: break leaves the for loop.
            break

    # A test with pytest.raises checks something, so it passes all three checks: we return None to keep it.
    if raises:
        return None

    # has_assert starts False: no assert found yet.
    has_assert = False

    # We go through every part of the test's code.
    for n in nodes:
        # If the part is an assert (ast.Assert), the test checks something.
        if isinstance(n, ast.Assert):
            # We found one, so has_assert becomes True.
            has_assert = True

            # One is enough, so we stop looking: break leaves the for loop.
            break

    # The mistake this catches: a test with neither pytest.raises nor an assert always passes, so it looks like coverage and proves nothing. We reject it.
    if not has_assert:
        return "reject: it checks nothing"

    # A test that passes all three checks is kept, so we return None. Running it comes next: one that fails may have found a real bug.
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
