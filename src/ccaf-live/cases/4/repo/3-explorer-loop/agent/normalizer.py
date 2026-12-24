"""
How a tool result goes back to Claude: short, and honest about gaps.

A result is sent again with every later request: a long one costs a lot.
  - Trimming alone is a trap: Claude can't see that something is gone,
    and searches again with other words.
  - So every cut says what was left out and which call brings it back.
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

    # Step 5: Normalize tool output (trim verbose fields), to prevent context bloat, and say inside it what was cut.
    #
    #   A tool result is sent again with every later request, so a long file or a Grep with 25 matches fills the context fast. But a silent cut is a trap: Claude can't see that something is gone, and searches again with other words.
    #
    #   Good practice: Trim long tool results, and say inside the result what was cut and how to get it, because Claude can't see what silently went missing.
    #   Bad practice: Sending every long file whole fills the context fast; cutting it with no note makes Claude think the rest isn't there and search again.
    #
    #   So a long result keeps only part of itself, the first and last lines of a file or the first matches of a search, with a note of what is left out and the call that brings it back: normalize_output(name, result) does it for Read, Grep and Glob.
    # For a Read, head names the file and its total lines, so Claude knows how long it is.
    if name == "Read":
        lines, first = result["lines"], result["first"]
        head = f"{result['file']}, {result['total']} lines"
        # A result of FIRST_LINES + LAST_LINES lines or fewer goes back whole, numbered by numbered(lines, first).
        if len(lines) <= FIRST_LINES + LAST_LINES:
            return "\n".join([head, *numbered(lines, first)]), ""
        # A longer one keeps its first 50 and last 10 lines; the note in the gap gives the Read offset that brings the rest.
        gap, end = first + FIRST_LINES, first + len(lines) - LAST_LINES
        note = f"lines {gap}-{end - 1} are left out"
        return "\n".join([head, *numbered(lines[:FIRST_LINES], first),
                          f"[{note}. To see them, Read {result['file']} with offset {gap}.]",
                          *numbered(lines[-LAST_LINES:], end)]), note
    # A Grep keeps MOST_MATCHES matches; left counts the rest by file, so the note can say where they are.
    if name == "Grep":
        found = [f"{m['file']}:{m['line']}: {short(m['text'])}" for m in result["matches"]]
        left = Counter(m["file"] for m in result["matches"][MOST_MATCHES:])
        what, how, most = "matches", "To see them, Grep with one of these as path, or a longer pattern", MOST_MATCHES
    # A Glob keeps MOST_FILES files, and left counts the rest by their top folder.
    else:
        found, what, how, most = result["files"], "files", "To see them, use a longer pattern", MOST_FILES
        left = Counter(file.split("/")[0] for file in found[MOST_FILES:])

    head = f"{len(found)} {what}" if found else f"No {what} found"
    if not left:
        return "\n".join([head, *found]), ""
    note = f"{sum(left.values())} of {len(found)} {what} are left out"
    where = ", ".join(f"{file} ({count})" for file, count in left.items())
    return "\n".join([head, *found[:most], f"[{note}: {where}. {how}.]"]), note
