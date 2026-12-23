"""
C2.5 · Reads the pull request's diff: numbers its lines for Claude, and says which lines can take a comment

  python -m ci.diff_lines pull_request/change.diff    print the diff with line numbers (the workflow does this)

A diff names the first line of each block and leaves the counting to the reader. A model can miscount, and then the
comment is on the wrong line. So code counts here, and Claude copies the number.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

HUNK = re.compile(r"@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")  # how many old lines, first new line, how many new lines


def load(path: Path | str) -> str:
    """A diff as text, line for line as git wrote it. A file in the diff may not be UTF-8, so bad bytes don't stop us."""
    return Path(path).read_bytes().decode("utf-8", errors="replace")


def read_diff(diff: str) -> tuple[str, set[tuple[str, int]]]:
    """The numbered diff, and every (path, line) of the new files that the diff shows: added lines and the unchanged
    ones around them. GitHub takes an inline comment (side RIGHT) on these lines and refuses all others."""
    numbered: list[str] = []
    shown: set[tuple[str, int]] = set()
    path, line, old_left, new_left = "", 0, 0, 0
    for text in diff.replace("\r\n", "\n").rstrip("\n").split("\n"):
        if old_left <= 0 and new_left <= 0:  # between two blocks: file names, or the start of the next block
            if hunk := HUNK.match(text):
                old_left, line, new_left = int(hunk[1] or 1), int(hunk[2]), int(hunk[3] or 1)
            elif text.startswith("+++ "):
                path = text[4:].rstrip("\t").removeprefix("b/")
            numbered.append(text)
        elif text.startswith("-"):  # counted, not guessed from the text: a removed SQL comment looks like "--- a note"
            old_left -= 1
            numbered.append(f"      {text}")
        elif text.startswith("\\"):  # "\ No newline at end of file"
            numbered.append(f"      {text}")
        else:
            shown.add((path, line))
            numbered.append(f"{line:5} {text or ' '}")
            old_left, new_left, line = old_left - (not text.startswith("+")), new_left - 1, line + 1
    return "\n".join(numbered) + "\n", shown


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python -m ci.diff_lines pr.diff")
    print(read_diff(load(sys.argv[1]))[0], end="")
