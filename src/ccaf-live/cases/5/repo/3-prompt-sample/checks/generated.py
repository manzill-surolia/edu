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


def problems(pull: Pull, code: str) -> list[Problem]:
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return [Problem(BROKEN, "it is not valid Python")]
    found = [Problem(OWN_DATA, f"it builds its own {name}") for name in sorted(names_in(tree) & RECORDS)]
    if why := unsafe(tree):
        return [*found, Problem(BROKEN, f"not run: {why}")]

    # Step 3: Analyze test generation failures: run the same tests on the code with and before the pull request.
    #
    #   A test called test_refunds_are_rounded can still pass on the old code, which didn't round at all; then it never tested the change. Tests like that miss edge cases specific to your domain, such as rounding or time zones in billing. A name proves nothing, but running the test does: only a test that passes after the change and fails before it has seen the change.
    #
    #   Good practice: Run each test Claude writes on the code before and after the change: only a test that fails before and passes after really tests the change.
    #   Bad practice: Trusting a name like test_refunds_are_rounded: it can pass on the old code too, which didn't round at all, so it tests nothing new.
    #
    #   So code runs every generated test twice, on pull.after and on pull.before, and notes the tests that only pass after, in problems(pull, code).
    # run(code, pull, version) runs the tests against that version of the changed function; why says why the file didn't start.
    after, why = run(code, pull, pull.after)
    before, _ = run(code, pull, pull.before)
    # A test sees the change when it passes on the new code and doesn't pass, or doesn't exist, on the old one.
    sees_change = {test for test, ran in after.items() if ran.passed and not (test in before and before[test].passed)}

    if not after:  # it didn't start, or Claude wrote no test
        return [*found, Problem(BROKEN, f"it doesn't start: {why}") if why else Problem(EDGE_CASE, "there is no test in it")]
    if not names_in(tree) & (FIXTURES | RECORDS):  # each function takes a user, orders or an invoice: where are they from?
        found.append(Problem(OWN_DATA, "it uses none of the fixtures"))
    everyday = {ran.answers: ran.name for ran in run(EXISTING, pull, pull.after)[0].values() if ran.answers}
    empty = without_assertion(tree)
    for test, ran in after.items():
        if not ran.passed:
            found.append(Problem(BROKEN, f"{ran.name} fails on the new code"))
        elif not ran.answers or ran.name in empty:
            found.append(Problem(BROKEN, f"{ran.name} checks nothing"))
        elif test not in sees_change and ran.answers in everyday:  # the same calls, the same kinds of answers
            found.append(Problem(REPEAT, f"{ran.name} repeats {everyday[ran.answers]}"))
    if not sees_change:
        same = [ran.name for ran in after.values() if ran.passed]
        found.append(Problem(EDGE_CASE, f"{same[-1]} passes on the old code too" if same else "no test sees the change"))
    return found
