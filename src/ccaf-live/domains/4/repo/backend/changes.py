"""
The pull requests that wait for a review: changes to paydesk, the program with which Oakrow pays its suppliers.

Each one is a real diff in backend/pull_requests/. numbered() writes the line numbers beside the code, so that a finding
can name its line and nobody has to count. A large change can also be read file by file. One of them, PR-68, was written
by Claude: AUTHOR holds the task it got and what it said about its work.
"""

from __future__ import annotations

import re
from pathlib import Path

FOLDER = Path(__file__).resolve().parent / "pull_requests"
FILES = {f"PR-{path.name.split('-')[0]}": path for path in sorted(FOLDER.glob("*.diff"))}
AUTHOR = {"PR-68": ("Change paydesk: every amount is a whole number of cents from now on.",  # the task, then its own report
                    (FOLDER / "68-author.txt").read_text(encoding="utf-8").strip())}
PULL_REQUESTS = {pr: path.stem.split("-", 1)[1].replace("-", " ") for pr, path in FILES.items()}  # its number -> its title


def diff_of(pr: str) -> str:
    """The diff as git writes it. A pull request that doesn't exist is an error, not an empty change."""
    if pr not in FILES:
        raise LookupError(f"no pull request {pr}")
    return FILES[pr].read_text(encoding="utf-8")


def lines_of(pr: str) -> list[tuple[str, int, str, str]]:
    """(file, line number in the new version, "+" or " ", text) for every line that is there after the change."""
    found, file, number = [], "", 0
    for line in diff_of(pr).splitlines():
        if line.startswith("+++ "):
            file = line[4:].removeprefix("b/")
        elif start := re.match(r"@@ -\S+ \+(\d+)", line):
            number = int(start[1])
        elif number and line[:1] in ("+", " "):
            found.append((file, number, line[0], line[1:]))
            number += 1
        elif line.startswith("diff "):
            number = 0
    return found


def files_of(pr: str) -> list[str]:
    """The files that a change touches, in the order in which git lists them."""
    return list(dict.fromkeys(file for file, *_ in lines_of(pr)))


def numbered(pr: str, only: str | None = None) -> str:
    """The change as a reviewer reads it: the file's name, then its lines with their numbers. "+" marks a new line.
    `only` picks one of its files. A file that isn't in the change is an error, not an empty change."""
    if only is not None and only not in files_of(pr):
        raise LookupError(f"no file {only} in {pr}")
    shown, last = [], ""
    for file, number, mark, code in (line for line in lines_of(pr) if only in (None, line[0])):
        if file != last:
            shown.append(file)
            last = file
        shown.append(f"{number:>4} {mark} {code}".rstrip())
    return "\n".join(shown)
