"""
C5.3 · Runs a test file on one version of the changed function, and writes down what the function answered

The file runs inside this program, with the function in billing/ exchanged for the time of the run. That way the same
tests can run on the code with the pull request and on the code before it. unsafe() refuses a file that reaches for
more than billing. It is a filter, not a sandbox: if strangers can open pull requests, run the tests in a container.
"""

from __future__ import annotations

import ast
import importlib
import unittest
from dataclasses import dataclass

from pull_requests.backlog import Pull

MODULES = ("unittest", "datetime", "decimal", "billing")  # what a generated test may import
FORBIDDEN = {"open", "exec", "eval", "compile", "input", "breakpoint", "globals", "vars", "getattr", "setattr", "delattr",
             "sys", "os", "builtins", "modules", "environ"}


@dataclass(frozen=True)
class Ran:
    name: str
    passed: bool
    answers: tuple[str, ...]  # one for every call of the changed function


def names_in(tree: ast.AST) -> set[str]:
    """Every name that the code uses or imports."""
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            found.add(node.id)
        elif isinstance(node, ast.Attribute):
            found.add(node.attr)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            found |= {part for alias in node.names for part in alias.name.split(".")}
    return found


def unsafe(tree: ast.AST) -> str | None:
    """A reason not to run this file, or None."""
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            modules = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module or "a relative path"]
            if other := [name for name in modules if name.split(".")[0] not in MODULES]:
                return f"it imports {other[0]}"
    names = names_in(tree)
    bad = sorted(names & FORBIDDEN) + sorted(name for name in names if name.startswith("__") and name != "__name__")
    return f"it uses {bad[0]}" if bad else None


def kind(answer: object) -> str:
    """The type of an answer. An empty list or a zero is another kind of answer than a full one."""
    return type(answer).__name__ + ("" if answer else ", empty or zero")


def recorder(function, answers: list[str]):
    """The same function, but every answer leaves a note."""
    def recorded(*args, **kwargs):
        try:
            answer = function(*args, **kwargs)
        except Exception as error:
            answers.append(type(error).__name__)
            raise
        answers.append(kind(answer))
        return answer

    return recorded


def run(code: str, pull: Pull, version: str) -> tuple[dict[str, Ran], str]:
    """({test id: what happened}, why the file doesn't start). `version` is pull.after or pull.before."""
    module = importlib.import_module(f"billing.{pull.area}")
    changed, on_disk, answers = {"__name__": module.__name__}, getattr(module, pull.function), []
    exec(version, changed)
    setattr(module, pull.function, recorder(changed[pull.function], answers))
    file, ran = {"__name__": "generated"}, {}
    try:
        exec(code, file)
        for group in list(file.values()):
            if isinstance(group, type) and issubclass(group, unittest.TestCase) and group.__module__ == "generated":
                for test in unittest.defaultTestLoader.loadTestsFromTestCase(group):
                    answers.clear()
                    result = unittest.TestResult()
                    unittest.TestSuite([test]).run(result)  # a suite also runs setUpClass
                    passed = result.wasSuccessful() and not result.skipped and not result.expectedFailures
                    ran[test.id()] = Ran(test.id().split(".")[-1], passed, tuple(answers))
    except (Exception, SystemExit) as error:
        return {}, f"{type(error).__name__}: {error}"
    finally:
        setattr(module, pull.function, on_disk)
    return ran, ""
