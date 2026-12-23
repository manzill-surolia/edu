"""
The code under review, as text: what goes to Claude on stdin.

Every file starts with its name, and with line numbers when an answer has to point at a line.
"""

from __future__ import annotations

from pathlib import Path

from runner.claude_cli import ROOT

SHOP = ROOT / "shop"
FIRST_PUSH = SHOP / "first_push"  # the pull request: Claude Code started here also loads shop/CLAUDE.md
SECOND_PUSH = SHOP / "second_push"  # the same files after the author's next push


def python_files(push: Path, folder: str = "shop") -> list[str]:
    """The Python files of one folder, named the way a finding names them: shop/cart.py."""
    return [path.relative_to(push).as_posix() for path in sorted((push / folder).glob("*.py"))]


def labelled(folder: Path, file: str, numbers: bool = False) -> str:
    lines = (folder / file).read_text(encoding="utf-8").splitlines()
    return f"=== {file}\n" + "\n".join(f"{n}: {line}" if numbers else line for n, line in enumerate(lines, 1))


def as_text(folder: Path, files: list[str], numbers: bool = False) -> str:
    return "\n\n".join(labelled(folder, file, numbers) for file in files)
