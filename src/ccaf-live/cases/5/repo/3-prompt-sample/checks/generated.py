"""
The checks of a generated test file: code finds what is wrong with it.

  problems(pull, code)   a list of Problem, empty when the file is good

  own data   it builds a user, an order or an invoice by hand,
             not with billing/tests/fixtures.py
  repeat     a test does the same as one in
             billing/tests/test_everyday.py
  edge case  no test fails on the code before the pull request:
             the case that the change is about is missing
  broken     a test doesn't run, fails on the pull request's code
             or checks nothing

The checks run the tests. They don't ask Claude what the tests cover.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass

from billing.tests import fixtures
from checks.runner import names_in, run, unsafe
from pull_requests.backlog import BILLING, Pull

OWN_DATA, REPEAT, EDGE_CASE, BROKEN = "own data", "repeat", "edge case", "broken"
RECORDS = {"User", "Order", "Invoice", "Mock", "MagicMock"}  # what a test builds its own data with
FIXTURES = {name for name in vars(fixtures) if name.startswith("create_")}
EXISTING = (BILLING / "tests" / "test_everyday.py").read_text(encoding="utf-8")


@dataclass(frozen=True)
class Problem:
    kind: str
    text: str


def without_assertion(tree: ast.AST) -> set[str]:
    """The tests that compare nothing, also not in a helper they call. They always pass."""
    functions = {node.name: node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
    compare = set()
    # A function compares something when ast.walk() finds in it an assert, or an attribute such as self.assertEqual or self.fail.
    for name, node in functions.items():
        for part in ast.walk(node):
            if isinstance(part, ast.Assert) or isinstance(part, ast.Attribute) and part.attr.startswith(("assert", "fail")):
                compare.add(name)
                break
    return {name for name, node in functions.items() if name not in compare and not names_in(node) & compare}


# We define problems(): it checks one generated test file for a pull request and lists what is wrong with it, empty when the file is good (-> list[Problem]).
def problems(pull: Pull, code: str) -> list[Problem]:
    # ast.parse() reads the code as a Python tree; if it is not valid Python (SyntaxError, ValueError), we return one BROKEN problem.
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return [Problem(BROKEN, "it is not valid Python")]

    # names_in(tree) gives every name the code uses; each one that is also in RECORDS (User, Order, Invoice, Mock ...) is an OWN_DATA problem (the brackets are a short for loop).
    found = [Problem(OWN_DATA, f"it builds its own {name}") for name in sorted(names_in(tree) & RECORDS)]

    # unsafe(tree) gives a reason not to run the file (an import outside MODULES, or a name such as open or exec), or None; with one we return the problems so far and a BROKEN one (`*` lays them out).
    if why := unsafe(tree):
        return [*found, Problem(BROKEN, f"not run: {why}")]

    #   Good practice: Run each test the model writes on the code before and after the change: only a test that fails before and passes after really tests the change.

    #   Bad practice: Trusting a name like test_refunds_are_rounded: it can pass on the old code too, which didn't round at all, so it tests nothing new.

    # Step 3:

    # run() runs the tests on the code with the pull request (pull.after): after is {test id: what happened}, why is the reason when the file doesn't start.
    after, why = run(code, pull, pull.after)

    # We run the same tests on the code before the pull request (pull.before); the reason is not needed here, so _.
    before, _ = run(code, pull, pull.before)

    # A test sees the change when it passes on the new code and doesn't pass, or doesn't exist, on the old one (the braces are a short for loop that makes a set).
    sees_change = {test for test, ran in after.items() if ran.passed and not (test in before and before[test].passed)}

    # If no test ran, it didn't start (BROKEN, with why) or the model wrote no test (EDGE_CASE); we return the problems so far with that one.
    if not after:
        return [*found, Problem(BROKEN, f"it doesn't start: {why}") if why else Problem(EDGE_CASE, "there is no test in it")]

    # Each function takes a user, orders or an invoice: if the code names no fixture and no record (`&` keeps the names in both sets), where are they from? We append an OWN_DATA problem.
    if not names_in(tree) & (FIXTURES | RECORDS):
        found.append(Problem(OWN_DATA, "it uses none of the fixtures"))

    # We run the tests of test_everyday.py on the new code: everyday maps the kinds of answers a test's calls got -> its name, to spot a repeat ([0] takes the results, not the reason).
    everyday = {ran.answers: ran.name for ran in run(EXISTING, pull, pull.after)[0].values() if ran.answers}

    # without_assertion(tree) gives the tests that compare nothing, so they always pass.
    empty = without_assertion(tree)

    # We look at every test that ran on the new code.
    for test, ran in after.items():
        # Each test gets at most one problem, the first that fits; a test that fails on the new code is BROKEN.
        if not ran.passed:
            found.append(Problem(BROKEN, f"{ran.name} fails on the new code"))

        # Else, a test that never called the changed function (no answers), or compares nothing, checks nothing: BROKEN.
        elif not ran.answers or ran.name in empty:
            found.append(Problem(BROKEN, f"{ran.name} checks nothing"))

        # Else, a test that doesn't see the change and makes the same calls with the same kinds of answers as an existing test is a REPEAT of it.
        elif test not in sees_change and ran.answers in everyday:
            found.append(Problem(REPEAT, f"{ran.name} repeats {everyday[ran.answers]}"))

    # If no test sees the change, the edge case the pull request is about is missing.
    if not sees_change:
        # same lists the tests that pass on the new code (the brackets are a short for loop).
        same = [ran.name for ran in after.values() if ran.passed]

        # We append an EDGE_CASE problem: the last of them ([-1]) passes on the old code too, or, with none, no test sees the change.
        found.append(Problem(EDGE_CASE, f"{same[-1]} passes on the old code too" if same else "no test sees the change"))

    # We return every problem found; an empty list means the file is good.
    return found
