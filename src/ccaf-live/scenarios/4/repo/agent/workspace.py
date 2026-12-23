"""
A throwaway copy of the old code. Every agent works on a copy, so legacy/depot/ never changes

changes() compares the copy with the original. That is the evidence, whatever the agent's answer claims.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import weakref
from pathlib import Path

from claude_env import LIVE

LEGACY = Path(__file__).resolve().parents[1] / "legacy" / "depot"


class ToolError(Exception):
    """A failure Claude should read and react to."""


def files_in(root: Path) -> list[str]:
    """All files, as paths from the project's root."""
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*")
                  if p.is_file() and "__pycache__" not in p.parts)


class Workspace:
    """A temporary copy of a codebase."""

    def __init__(self, source: Path = LEGACY):
        self.source = source
        folder = Path(tempfile.mkdtemp()).resolve()
        weakref.finalize(self, shutil.rmtree, folder, ignore_errors=True)  # deleted together with this object
        self.root = folder / "depot"
        shutil.copytree(source, self.root, ignore=shutil.ignore_patterns("__pycache__"))

    def files(self) -> list[str]:
        return files_in(self.root)

    def path(self, name: str) -> Path:
        full = (self.root / name).resolve()  # an absolute name replaces root, so it is checked too
        if full != self.root and self.root not in full.parents:
            raise ToolError(f"{name} is outside the project")
        return full

    def name_of(self, name: str) -> str:
        """One name per file: ./shop/tax.py and its absolute path are both shop/tax.py."""
        return self.path(name).relative_to(self.root).as_posix()

    def text(self, name: str) -> str:
        path = self.path(name)
        if not path.is_file():
            raise ToolError(f"{name} does not exist")
        return path.read_text(encoding="utf-8")

    def changes(self) -> tuple[list[str], list[str]]:
        """Which files differ from the original, and which are new."""
        old = files_in(self.source)
        changed = [name for name in old if self.text(name) != (self.source / name).read_text(encoding="utf-8")]
        return changed, [name for name in self.files() if name not in old]

    def run_tests(self) -> tuple[int, str]:
        """Depot's own tests, on the copy: exit code and output."""
        if LIVE:  # Claude has edited this code, so run it in a separate process with a time limit
            import subprocess
            done = subprocess.run([sys.executable, "-B", "tests.py"], cwd=self.root, timeout=30,
                                  capture_output=True, text=True)
            return done.returncode, (done.stdout + done.stderr[-800:]).strip()
        # A browser can't start a second process, so the scripted run executes the same file in this one.
        import contextlib
        import io
        import runpy

        def forget() -> None:
            for name in [m for m in sys.modules if m == "shop" or m.startswith("shop.")]:
                del sys.modules[name]

        out, code, keep = io.StringIO(), 0, sys.dont_write_bytecode
        sys.path.insert(0, str(self.root))
        sys.dont_write_bytecode = True
        forget()
        try:
            with contextlib.redirect_stdout(out):
                runpy.run_path(str(self.root / "tests.py"), run_name="__main__")
        except SystemExit as exc:
            code = int(exc.code or 0)
        finally:
            sys.path.remove(str(self.root))
            sys.dont_write_bytecode = keep
            forget()
        return code, out.getvalue().strip()
