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


# problems(): checks one test file that the model wrote for a pull request and lists what is wrong with it.
#   def problems(...)  makes a function with this name; try_sample()
#                      in refine/sample.py and collect() in ci/batch.py
#                      run it
#   pull: Pull         input: the pull request, 1053
#   code: str          input: the model's test file, "import unittest"
#   -> list[Problem]   returns the problems; [] when the file is good
def problems(pull: Pull, code: str) -> list[Problem]:
    # We read the code as a Python tree with ast.parse(); if it is not valid Python (SyntaxError, ValueError), we return one BROKEN problem.
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return [Problem(BROKEN, "it is not valid Python")]

    # Each name the code uses that is also in RECORDS gives an OWN_DATA problem, in alphabetical order (the brackets are a short for loop).
    #   names_in(tree)         every name the code uses: "User", "refund"
    #   & RECORDS              keeps the names in both sets: "User"
    #   sorted(...)            those names, in alphabetical order
    #   [... for name in ...]  one OWN_DATA problem for each name
    found = [Problem(OWN_DATA, f"it builds its own {name}") for name in sorted(names_in(tree) & RECORDS)]

    # We ask unsafe(tree) for a reason not to run the file (an import outside MODULES, or a name such as open or exec); it gives None when there is none.
    why = unsafe(tree)

    # If there is a reason, we don't run the file: we return the problems so far and a BROKEN one with the reason (`*` lays the problems out in the new list).
    if why:
        return [*found, Problem(BROKEN, f"not run: {why}")]

    #   Good practice: Run each test the model writes on the code before and after the change: only a test that fails before and passes after really tests the change.

    #   Bad practice: Trusting a name like test_refunds_are_rounded: it can pass on the old code too, which didn't round at all, so it tests nothing new.

    # Step 3:

    # We run the tests on the code with the pull request (pull.after) with run(): after maps each test's id to what happened, why is the reason when the file doesn't start.
    #   after, why = ...  fills two names from the pair that run() gives
    after, why = run(code, pull, pull.after)

    # We run the same tests on the code before the pull request (pull.before); the reason is not needed here, so it goes into _.
    before, _ = run(code, pull, pull.before)

    # sees_change starts as an empty set: the tests that see the change.
    sees_change = set()

    # We go through every test that ran on the new code, with what happened to it.
    for test, ran in after.items():
        # If the test fails on the new code, it doesn't see the change, so we go on with the next test (continue).
        if not ran.passed:
            continue

        # If the test also passes on the old code, it doesn't see the change either: it would pass without it.
        if test in before and before[test].passed:
            continue

        # The test passes on the new code and fails, or doesn't exist, on the old one: we add it to sees_change.
        sees_change.add(test)

    # If no test ran, the file didn't start or the model wrote no test, and we return early.
    if not after:
        # If run() gave a reason (why), the file didn't start: we return the problems so far and a BROKEN one with the reason.
        if why:
            return [*found, Problem(BROKEN, f"it doesn't start: {why}")]

        # If not, the model wrote no test: we return the problems so far and an EDGE_CASE one.
        return [*found, Problem(EDGE_CASE, "there is no test in it")]

    # Each function takes a user, orders or an invoice: if the code names no fixture and no record, where are they from? We append an OWN_DATA problem.
    #   names_in(tree)      every name the code uses
    #   FIXTURES | RECORDS  one set of both: "create_user", "User", ...
    #   ... & ...           the names in both sets; empty when none is used
    #   if not ...          True when that set is empty
    if not names_in(tree) & (FIXTURES | RECORDS):
        found.append(Problem(OWN_DATA, "it uses none of the fixtures"))

    # We run the tests of test_everyday.py (EXISTING) on the new code with run(), to spot a test that repeats one of them.
    everyday_run = run(EXISTING, pull, pull.after)

    # We keep the first of the two ([0]): what happened to each test, without the reason.
    everyday_results = everyday_run[0]

    # everyday starts as an empty dict: the kinds of answers a test's calls got -> the name of the existing test.
    everyday = {}

    # We go through what happened to each existing test.
    for ran in everyday_results.values():
        # If its calls got answers, we note its name under those answers; a later test with the same answers takes the place of an earlier one.
        if ran.answers:
            everyday[ran.answers] = ran.name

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
        # same starts as an empty list: the names of the tests that pass on the new code.
        same = []

        # We go through what happened to each test on the new code.
        for ran in after.values():
            # If the test passed, we append its name to same.
            if ran.passed:
                same.append(ran.name)

        # If some test passed, the text names the last of them ([-1]): it passes on the old code too.
        if same:
            edge_case_text = f"{same[-1]} passes on the old code too"
        else:
            # If none passed, the text says that no test sees the change.
            edge_case_text = "no test sees the change"

        # We append an EDGE_CASE problem with that text.
        found.append(Problem(EDGE_CASE, edge_case_text))

    # We return every problem found; an empty list means the file is good.
    return found
