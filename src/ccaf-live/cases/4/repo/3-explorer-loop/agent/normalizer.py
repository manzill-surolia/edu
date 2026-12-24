"""
C4.3 · What a tool result looks like when it goes back to Claude: short, and honest about what is missing

A result stays in the conversation and is sent again with every later request, so a long one is paid for many times.
Trimming alone is a trap: Claude can't see that something is gone, and searches again with other words. So every cut
says what was left out and which call brings it back.
"""

from __future__ import annotations

from collections import Counter

FIRST_LINES, LAST_LINES = 50, 10  # of a file with more than 60 lines
MOST_MATCHES = 20  # of a Grep
MOST_FILES = 50  # of a Glob
WIDEST = 300  # characters of one line: a generated file can be one line of a megabyte


def short(line: str) -> str:
    return line if len(line) <= WIDEST else f"{line[:WIDEST]} [line cut at {WIDEST} characters]"


def numbered(lines: list[str], first: int) -> list[str]:
    return [f"{number}\t{short(line)}" for number, line in enumerate(lines, first)]


def normalize_output(name: str, result: dict) -> tuple[str, str]:
    """The text that Claude gets, and a short note for the log: "" when nothing was cut."""
    if "error" in result:
        return result["error"], ""

    # Step 5: Trim a long result, and say so inside it. The note names what is missing and the call that
    # brings it, so Claude can fetch the rest instead of guessing with one more search.
    if name == "Read":
        lines, first = result["lines"], result["first"]
        head = f"{result['file']}, {result['total']} lines"
        if len(lines) <= FIRST_LINES + LAST_LINES:
            return "\n".join([head, *numbered(lines, first)]), ""
        gap, end = first + FIRST_LINES, first + len(lines) - LAST_LINES
        note = f"lines {gap}-{end - 1} are left out"
        return "\n".join([head, *numbered(lines[:FIRST_LINES], first),
                          f"[{note}. To see them, Read {result['file']} with offset {gap}.]",
                          *numbered(lines[-LAST_LINES:], end)]), note
    if name == "Grep":
        found = [f"{m['file']}:{m['line']}: {short(m['text'])}" for m in result["matches"]]
        left = Counter(m["file"] for m in result["matches"][MOST_MATCHES:])
        what, how, most = "matches", "To see them, Grep with one of these as path, or a longer pattern", MOST_MATCHES
    else:
        found, what, how, most = result["files"], "files", "To see them, use a longer pattern", MOST_FILES
        left = Counter(file.split("/")[0] for file in found[MOST_FILES:])

    head = f"{len(found)} {what}" if found else f"No {what} found"
    if not left:
        return "\n".join([head, *found]), ""
    note = f"{sum(left.values())} of {len(found)} {what} are left out"
    where = ", ".join(f"{file} ({count})" for file, count in left.items())
    return "\n".join([head, *found[:most], f"[{note}: {where}. {how}.]"]), note
