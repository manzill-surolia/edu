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


# We define normalize_output(): it makes the text the model gets from one tool result, and a short note for the log, "" when nothing was cut (-> tuple[str, str]).
def normalize_output(name: str, result: dict) -> tuple[str, str]:
    # If the tool failed, the model gets the error text as it is, and nothing was cut.
    if "error" in result:
        return result["error"], ""

    #   Good practice: Trim long tool results, and say inside the result what was cut and how to get it, because the model can't see what silently went missing.

    #   Bad practice: Sending every long file whole fills the context fast; cutting it with no note makes the model think the rest isn't there and search again.

    # Step 5:

    # If the tool was Read, the result holds the lines of one file.
    if name == "Read":
        # We take the lines that were read, and the number of the first one.
        lines, first = result["lines"], result["first"]

        # head is the first line of the text: the file's name and how many lines it has in all.
        head = f"{result['file']}, {result['total']} lines"

        # A result of FIRST_LINES + LAST_LINES lines or fewer goes back whole under head, each line numbered by numbered(lines, first) (`*` lays the list out item by item).
        if len(lines) <= FIRST_LINES + LAST_LINES:
            return "\n".join([head, *numbered(lines, first)]), ""

        # A longer one keeps its first 50 and last 10 lines: gap is the number of the first line left out, end the number of the first of the last 10.
        gap, end = first + FIRST_LINES, first + len(lines) - LAST_LINES

        # note says which lines are left out.
        note = f"lines {gap}-{end - 1} are left out"

        # We return head, the first 50 lines, the note in the gap with the Read offset that brings the rest, and the last 10 lines; the note goes to the log too.
        return "\n".join([head, *numbered(lines[:FIRST_LINES], first),
                          f"[{note}. To see them, Read {result['file']} with offset {gap}.]",
                          *numbered(lines[-LAST_LINES:], end)]), note

    # If the tool was Grep, we keep MOST_MATCHES matches, and count the rest by file, so the note can say where they are.
    if name == "Grep":
        # found writes every match as "file:line: text", and short() cuts a very long line (the brackets are a short for loop).
        found = [f"{m['file']}:{m['line']}: {short(m['text'])}" for m in result["matches"]]

        # Counter counts the matches beyond MOST_MATCHES by their file.
        left = Counter(m["file"] for m in result["matches"][MOST_MATCHES:])

        # what names the items, how says which call brings the rest, and most is how many we keep.
        what, how, most = "matches", "To see them, Grep with one of these as path, or a longer pattern", MOST_MATCHES
    else:
        # Any other tool is a Glob: found is its list of files, what, how and most are its words, and it keeps MOST_FILES files.
        found, what, how, most = result["files"], "files", "To see them, use a longer pattern", MOST_FILES

        # Counter counts the files beyond MOST_FILES by their top folder (split("/")[0] is the part before the first slash).
        left = Counter(file.split("/")[0] for file in found[MOST_FILES:])

    # head says how many matches or files were found, or that none were (`if … else`).
    head = f"{len(found)} {what}" if found else f"No {what} found"

    # If nothing is left out, the whole list goes back under head, and nothing was cut.
    if not left:
        return "\n".join([head, *found]), ""

    # note says how many of all the items are left out (sum adds up the counts in left).
    note = f"{sum(left.values())} of {len(found)} {what} are left out"

    # where lists each file or folder with how many of its items are left out, such as "web (3)".
    where = ", ".join(f"{file} ({count})" for file, count in left.items())

    # We return head, the first most items, and in brackets the note, where the rest is and how to see it; the note goes to the log too.
    return "\n".join([head, *found[:most], f"[{note}: {where}. {how}.]"]), note
