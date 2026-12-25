"""
Runs a version of the function against every case, says what differs.

refine/loop.py uses it for the code in Claude's replies.
  - In Claude Code, Claude can run the command below itself.
  - The code gets few built-ins and five modules: that stops accidents.
  - It is no sandbox, and an endless loop isn't stopped.
    So with --live you read the code and say yes before it runs.
  - To run code nobody has read, use a container.

Run:
  python -m checks.run_code demo/versions/examples_1.py   (any such file)
"""

from __future__ import annotations

import ast
import builtins
import copy
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

NAME = "transform_user_data"
CASES_FILE = Path(__file__).resolve().parents[1] / "examples" / "cases.json"
MODULES = ("__future__", "calendar", "datetime", "re", "typing")
# What the code may use without an import: these, and the usual exceptions.
# No open, no eval, no input.
NAMES = """abs all any bool callable chr dict divmod enumerate filter float frozenset hasattr int isinstance issubclass iter len
    list map max min next object ord property range repr reversed round set slice sorted staticmethod str sum super tuple type
    zip __import__ __build_class__""".split()
BUILTINS = {name: getattr(builtins, name) for name in NAMES}
BUILTINS |= {name: x for name, x in vars(builtins).items() if isinstance(x, type) and issubclass(x, Exception)}
BUILTINS["print"] = lambda *args, **options: None  # the code can print, but our output stays ours


class NotRun(Exception):
    """The code could not be used at all: it doesn't load, or it asks for something it may not have."""


@dataclass
class Result:
    number: int  # the case's place in examples/cases.json, from 1
    case: dict
    actual: object  # what the function returned, or the exception that stopped it
    differs: list[str] = field(default_factory=list)  # empty: the case passes


def load_cases() -> list[dict]:
    return json.loads(CASES_FILE.read_text(encoding="utf-8"))


def objection(code: str) -> str:
    """A reason not to run this code, found by reading it, or ''."""
    try:
        tree = ast.parse(code)
    except Exception as exc:  # noqa: BLE001 - whatever is wrong with the text, Claude has to hear about it
        return f"it is not Python that loads: {plain(exc)}"
    for node in ast.walk(tree):
        modules = []
        if isinstance(node, ast.Import):
            modules = [name.name for name in node.names]
        elif isinstance(node, ast.ImportFrom):
            modules = [node.module or "."]
        for module in modules:
            if module.split(".")[0] not in MODULES:
                return f"it imports {module}; only {', '.join(MODULES)} are allowed"
        name = node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else ""
        if name.startswith("__") and name != "__name__":
            return f"it uses {name}"
    return ""


def load(code: str, approve=None):
    """The function in this source. If the source can't be used, a function that raises NotRun with the reason, so that
    every case fails and the reason goes back to Claude. `approve` is asked before the code runs; it may stop the program."""
    why = objection(code)
    if not why:
        if approve:
            approve(code)
        space = {"__name__": "written_by_claude", "__builtins__": dict(BUILTINS)}
        try:
            exec(code, space)  # noqa: S102 - read the docstring at the top
        except Exception as exc:  # noqa: BLE001
            why = f"it stops while it loads: {plain(exc)}"
        else:
            if callable(space.get(NAME)):
                return space[NAME]
            why = f"it has no function {NAME}"

    def unusable(data):
        raise NotRun(why)

    return unusable


def plain(value: object) -> str:
    """A value or an exception on one short line."""
    if isinstance(value, NotRun):
        return str(value)
    try:
        line = f"{type(value).__name__}: {value}" if isinstance(value, Exception) else repr(value)
    except Exception:  # noqa: BLE001 - an object of Claude's own making can fail here too
        line = f"an object of the type {type(value).__name__}"
    line = line.replace("\n", " ")
    return line if len(line) <= 300 else line[:297] + "..."


def call(function, form: dict) -> object:
    """What the function returns for one form, or the exception that stopped it. It gets a copy, so it can't change ours."""
    try:
        return function(copy.deepcopy(form))
    except Exception as exc:  # noqa: BLE001
        return exc


def same(got: object, want: object) -> bool:
    """Equal in value and in type. Python's == would let 1 pass for True, and an object can claim to equal everything."""
    if type(got) is not type(want):
        return False
    if isinstance(want, dict):
        return got.keys() == want.keys() and all(same(got[k], want[k]) for k in want)
    if isinstance(want, list):
        return len(got) == len(want) and all(map(same, got, want))
    return got == want


def compare(got: object, want: dict) -> list[str]:
    """The exact places where the result differs from the expected one."""
    if isinstance(got, Exception):
        return [f"no result, {plain(got)}"]
    if type(got) is not dict:
        return [f"the result is {plain(got)}, not a dict"]
    differs = [f"{k} is {plain(got[k])}, should be {want[k]!r}" if k in got else f"{k} is missing, should be {want[k]!r}"
               for k in want if k not in got or not same(got[k], want[k])]
    return differs + [f"{plain(k)} should not be there" for k in got if k not in want]


#   Good practice: rerun every example on each new version, the ones that passed too, because a fix in one place can break another.

#   Bad practice: testing only the case you just asked the model to fix: an earlier case that now fails goes unnoticed until real data hits it.

# run_cases(): runs one version of the function on every case and gives back one Result per case, in order.
#   def run_cases(...)  makes a function with this name; with_cases() in
#                       refine/loop.py and main() here call it
#   function            input: one version of transform_user_data
#   cases: list[dict]   input: the cases of examples/cases.json, such as
#                       "a bad address: no email, and an error"
#   -> list[Result]     returns one Result per case, in the cases' order
def run_cases(function, cases: list[dict]) -> list[Result]:
    # Step 4:

    # We start an empty list, results.
    results = []

    # We go through every case with its number, the ones that passed before too.
    #   enumerate(cases, 1)      each case with its number: 1, 2, 3, 4
    #   for number, case in ...  fills two names from each pair
    for number, case in enumerate(cases, 1):
        # call() runs the version on a copy of the case's input, and gives back the exception if it stops.
        got = call(function, case["input"])

        # compare() lists every key whose value differs from case["output"], is missing, or should not be there; an empty list means the case passes.
        differs = compare(got, case["output"])

        # We append a Result for this case: its number, the case, what came back and the differences.
        results.append(Result(number, case, got, differs))

    # We return the results of all cases.
    return results


def main() -> int:
    files = [a for a in sys.argv[1:] if not a.startswith("-")]
    if len(files) != 1 or not Path(files[0]).is_file():
        print(f"usage: python -m checks.run_code FILE     a Python file with the function {NAME}")
        return 2
    results = run_cases(load(Path(files[0]).read_text(encoding="utf-8")), load_cases())
    for r in results:
        print(f"case {r.number} {'FAILED' if r.differs else 'passed'}: {r.case['shows']}")
        if r.differs:
            print(f"  Input:    {r.case['input']!r}\n  Expected: {r.case['output']!r}\n  Actual:   {plain(r.actual)}\n  Mismatch: {'; '.join(r.differs)}")
    failed = sum(bool(r.differs) for r in results)
    print(f"{len(results) - failed} of {len(results)} cases pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
