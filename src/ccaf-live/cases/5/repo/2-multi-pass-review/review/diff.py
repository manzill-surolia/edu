"""
The diff of a pull request, cut into one piece per file.

  changed_files(diff)   {path: its rows}, in the order of the diff
  as_text(files)        the text that Claude gets: a line "=== path" above each file, a number before each line
  code_at(rows, line)   the code on one line of the new version

Claude gets the line numbers, so it doesn't have to count them, and a finding points at the right line.
"""

from __future__ import annotations

import re

Row = tuple[int, str, str]  # line number in the new version (0: a deleted line), "+", "-" or " ", the code


def path_of(header: str) -> str:
    """The file's path in the new version; for a deleted file, its old path."""
    old, new = re.search(r"^--- (.+)$", header, re.M)[1], re.search(r"^\+\+\+ (.+)$", header, re.M)[1]
    path = (old if new == "/dev/null" else new).rstrip("\t").strip('"')
    return re.sub(r"^[ab]/", "", path)


def changed_files(diff: str) -> dict[str, list[Row]]:
    """Every file with changed lines. A picture, or a file that was only renamed, has none and is left out."""
    files = {}
    for part in re.split(r"^(?=diff --git )", diff, flags=re.M):
        header, *hunks = re.split(r"^(?=@@ -)", part, flags=re.M)
        if not hunks:
            continue
        rows = files[path_of(header)] = []
        for hunk in hunks:
            number = int(re.match(r"@@ -\S+ \+(\d+)", hunk)[1])
            for line in hunk.split("\n")[1:]:
                mark, code = line[:1], line[1:]
                if mark == "-":
                    rows.append((0, mark, code))
                elif mark in ("+", " "):  # anything else is git's own remark "\ No newline at end of file"
                    rows.append((number, mark, code))
                    number += 1
    return files


def as_text(files: dict[str, list[Row]]) -> str:
    """A line of code can't look like a "=== path" line: there is always a number or a blank in front of it."""
    blocks = []
    # One block per file: a "=== path" line, then each row as its number (blank for a deleted line), its mark and its code.
    for path, rows in files.items():
        lines = [f"=== {path}"]
        for number, mark, code in rows:
            lines.append(f"{number or '':>4} {mark} {code}".rstrip())
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def paths_in(text: str) -> list[str]:
    """Which files a request holds."""
    return re.findall(r"^=== (.+)$", text, re.M)


def code_at(rows: list[Row], line: int) -> str:
    """"" when the new version has no such line. A deleted line has the number 0 and is never found."""
    return next((code.strip() for number, _, code in rows if number and number == line), "")
