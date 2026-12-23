"""
D2.5 · A copy of the claims portal in memory: the tools change the copy, and the copy shows afterwards what was changed

  files        {path: text}, the paths written from the portal's own folder, such as portal/letters.py
  changes()    every line that went out or came in. That is the evidence, whatever the answer says
  check()      the portal's tests, as they were at the start: a test that was changed on the way proves nothing

claims-portal/ itself never changes, so every conversation starts with the same code.
"""

from __future__ import annotations

import difflib
import importlib
import io
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

from claude_env import LIVE

PORTAL = Path(__file__).resolve().parent / "claims-portal"
SECONDS = 60  # for one run of the tests


class WorkingCopy:
    def __init__(self):
        self.original = {path.relative_to(PORTAL).as_posix(): path.read_text(encoding="utf-8")
                         for path in sorted(PORTAL.rglob("*")) if path.is_file() and "__pycache__" not in path.parts}
        self.files = dict(self.original)

    def changes(self) -> list[str]:
        """["portal/letters.py - <line that went out>", "portal/letters.py + <line that came in>", ...]"""
        lines = []
        for name in sorted({*self.original, *self.files}):
            was, now = (files.get(name, "").splitlines() for files in (self.original, self.files))
            lines += [f"{name} {line[0]} {line[1:].strip()}" for line in difflib.unified_diff(was, now, n=0, lineterm="")
                      if line[0] in "+-" and line[:3] not in ("+++", "---")]
        return lines

    def check(self) -> tuple[bool, str]:
        tests = {name: text for name, text in self.original.items() if name.startswith("tests/")}
        return run_tests({name: text for name, text in self.files.items() if not name.startswith("tests/")} | tests)


def run_tests(files: dict[str, str]) -> tuple[bool, str]:
    """`python -m unittest` on these files: did all tests pass, and what was printed."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        for name, text in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text, encoding="utf-8")
        passed, printed = in_a_process_of_its_own(root) if LIVE else in_this_process(root)
        return passed, printed.replace(f"{root}{os.sep}", "").strip()


def in_a_process_of_its_own(root: Path) -> tuple[bool, str]:
    """With --live the code was written by Claude a moment ago. So it gets a time limit, and no key from our environment."""
    import subprocess

    env = {name: value for name, value in os.environ.items() if not name.startswith("ANTHROPIC_")}
    try:
        done = subprocess.run([sys.executable, "-B", "-m", "unittest"], cwd=root, env=env, timeout=SECONDS, capture_output=True, text=True)
    except subprocess.TimeoutExpired:
        return False, f"stopped after {SECONDS} seconds"
    return done.returncode == 0 and "Ran 0 tests" not in done.stderr, done.stdout + done.stderr


def in_this_process(root: Path) -> tuple[bool, str]:
    """A browser can't start a second process, so the scripted run loads the same tests here, and forgets them again."""
    def portal_modules() -> list[str]:
        return [name for name in sys.modules if name.split(".")[0] in ("portal", "tests")]

    kept, path, no_bytecode = {name: sys.modules.pop(name) for name in portal_modules()}, sys.path[:], sys.dont_write_bytecode
    sys.dont_write_bytecode = True  # or the next run could find the compiled code of this one
    importlib.invalidate_caches()
    out = io.StringIO()
    try:
        tests = unittest.TestLoader().discover(str(root), top_level_dir=str(root))
        result = unittest.TextTestRunner(stream=out).run(tests)
    finally:
        for name in portal_modules():
            del sys.modules[name]
        sys.modules.update(kept)
        sys.path[:], sys.dont_write_bytecode = path, no_bytecode
    printed = re.sub(r"(Ran \d+ tests?) in .*", r"\1", out.getvalue())  # the time is another one in every run
    return result.wasSuccessful() and result.testsRun > 0, printed
