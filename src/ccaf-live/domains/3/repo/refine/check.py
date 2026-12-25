"""
Runs Claude's code on every case, and says exactly what differs.

  python -m refine.check slug      also: record, refund, stock

  - That line checks the file in your own copy of the shop,
    so the real Claude Code can run it after each change.
  - refine/next_message.py uses the same functions on the copy
    in memory.

The code is looked through before it runs.
  - It may import a few standard modules, and can't open a file.
  - That stops accidents. It is no sandbox; an endless loop runs on.
  - So with --live you read each version and say yes before it runs.
  - Code that nobody has read belongs in a container.
"""

from __future__ import annotations

import ast
import builtins
import copy
import json
import sys
from collections.abc import Callable
from dataclasses import dataclass

from claude_code.tools import copy_of_the_shop
from refine.cases import JOBS, Case, Job

MODULES = {"__future__", "asyncio", "collections", "dataclasses", "datetime", "decimal", "functools", "math", "re", "string", "typing", "unicodedata"}
NOT_HERE = {"open", "eval", "exec", "compile", "input", "breakpoint", "exit", "quit", "globals", "vars"}


class NotRun(Exception):
    """The code can't be used at all, so there is one thing to say and not one per case."""


@dataclass(frozen=True)
class Result:
    case: Case
    got: object  # what came back, or the exception that stopped it

    @property
    def right(self) -> bool:
        """Compared as JSON: 1 is not True there, and an exception or an object of the new code's own making is nothing."""
        try:
            return json.dumps(self.got, sort_keys=True) == json.dumps(self.case.want, sort_keys=True)
        except (TypeError, ValueError):
            return False


def objection(code: str) -> str:
    """Why this code doesn't get to run, or ''."""
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError) as problem:
        return f"it is not Python: {problem}"
    for node in ast.walk(tree):
        names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or "."] if isinstance(node, ast.ImportFrom) else []
        for name in names:
            if name.split(".")[0] not in MODULES:
                return f"it imports {name}. Use only {', '.join(sorted(MODULES))}"
        name = node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else ""
        if name in NOT_HERE or (name.startswith("__") and name not in ("__init__", "__name__")):
            return f"it uses {name}"
    return ""


def load(job: Job, files: dict[str, str], approve: Callable[[str], None] | None = None):
    """The function or class that Claude wrote. `approve` sees the code before it runs, and may stop the program."""
    code = files.get(job.path)
    if code is None:
        raise NotRun(f"there is no file {job.path}")
    if why := objection(code):
        raise NotRun(why)
    if approve:
        approve(code)
    safe = {name: thing for name, thing in vars(builtins).items() if name not in NOT_HERE} | {"print": lambda *a, **k: None}
    space = {"__name__": "refine.cases", "__builtins__": safe}
    try:
        exec(code, space)  # noqa: S102 - read the docstring at the top
    except (Exception, SystemExit) as problem:  # noqa: BLE001 - whatever is wrong with it, the model has to hear about it
        raise NotRun(f"it stops while it loads: {plain(problem)}") from None
    if not callable(space.get(job.name)):
        raise NotRun(f"it has no {job.name}")
    return space[job.name]


def check(job: Job, files: dict[str, str], approve: Callable[[str], None] | None = None) -> list[Result]:
    """Every case, also those that were right before: a repair in one place can break another one."""
    try:
        written = load(job, files, approve)
    except NotRun as problem:
        return [Result(case, problem) for case in job.cases]
    results = []
    for case in job.cases:
        try:
            got = job.run(written, copy.deepcopy(case.given))
        except (Exception, SystemExit) as problem:  # noqa: BLE001
            got = problem
        results.append(Result(case, got))
    return results


def right(results: list[Result]) -> int:
    return sum(result.right for result in results)


def plain(value: object) -> str:
    try:
        text = f"{type(value).__name__}: {value}" if isinstance(value, BaseException) else repr(value)
    except Exception:  # noqa: BLE001 - an object of the new code can fail here too
        text = f"an object of the type {type(value).__name__}"
    return text if len(text) <= 300 else text[:297] + "..."


# failures(): writes the next message to the model from the failing cases.
#   def failures(...)      makes a function with this name
#   job: Job               input: the job, with its file and its name
#   results: list[Result]  input: what came out, a Result for each case
#   -> str                 returns the message, or "" when no case failed
def failures(job: Job, results: list[Result]) -> str:
    # We start the list wrong empty: it will hold only the results whose case failed.
    wrong = []

    # We go through the results one by one, in the order of the cases.
    for result in results:
        # If the case of this result failed (result.right is False), we add the result at the end of wrong.
        if not result.right:
            wrong.append(result)

    # If nothing failed, there is nothing to report, so we return an empty text.
    if not wrong:
        return ""

    # If the code couldn't run at all (NotRun), every case has the same reason, so we say it once.
    if isinstance(wrong[0].got, NotRun):
        return f"I could not run {job.path}: {wrong[0].got}."

    #   Good practice: send back each failing case with its input, expected and actual output, and ask the model to fix the rule behind them, not only those inputs.

    #   Bad practice: replying "it still gets some titles wrong": the model can't see which cases fail or how, so it guesses again.

    # Step 4:

    # One block of text for each failed case: what went in, what has to come out, and what came out.
    #   [f"..." for ... in wrong]  a text for each failed result
    #   {job.name}                 the function or class: "slug"
    #   {result.case.shows}        what the case settles
    #   \n                         a line break: a block has four lines
    #   {result.case.given!r}      the input; !r writes it as Python does,
    #                              a text with its quote marks
    #   {result.case.want!r}       the expected result, written the same way
    #   {plain(result.got)}        what came out, as a short text
    blocks = [f"{job.name}: {result.case.shows}\n  input:    {result.case.given!r}\n  expected: {result.case.want!r}\n  got:      {plain(result.got)}"
              for result in wrong]

    # We return the message as one text: the count, the blocks, and what to repair.
    #   "\n".join([...])        puts a line break between the list's parts
    #   f"{len(wrong)} of ..."  the count comes first: "2 of 11 cases fail:"
    #   *blocks                 lays the blocks out one by one in the list
    #   "Repair the rule ..."   asks for the rule behind the cases
    return "\n".join([f"{len(wrong)} of {len(results)} cases fail:", *blocks,
                      "Repair the rule behind them, not only these inputs. Keep the other cases right."])


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in JOBS:
        print(f"usage: python -m refine.check {{{','.join(JOBS)}}}")
        return 2
    job = JOBS[sys.argv[1]]
    results = check(job, copy_of_the_shop())
    print(failures(job, results) or f"All {len(results)} cases are right.")
    return 0 if right(results) == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
