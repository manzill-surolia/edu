"""
What each match of a text search is: a use, comment, quote, longer name.

grep_files returns lines that hold some letters.
  - Python's tokenizer splits a file into names, strings and comments,
    so it can say what those letters are in each line.
  - This check needs no Claude and doesn't ask find_references.
  - On Python 3.10 and 3.11 a name inside an f-string counts as quoted
    text: there the tokenizer takes the f-string as one piece.
"""

from __future__ import annotations

import io
import tokenize

USE, DEFINITION, LONGER = "uses in code", "the definition", "part of a longer name"
COMMENT, QUOTED, OTHER = "in a comment", "text in quotes", "in a file that is not Python"
KINDS = [USE, DEFINITION, LONGER, COMMENT, QUOTED, OTHER]  # when a line holds two kinds, the first of these counts


def what_it_is(source: str, name: str) -> dict[int, str]:
    """{line: kind} for every line of a Python file that holds the letters of `name`."""
    kinds: dict[int, str] = {}
    before = ""  # the name or keyword in front of this one
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        # Step 2: Show the noisy results with false positives: sort each match of the text search by what it is.
        #
        #   grep_files only knows letters. Asked for UserService, it sends back every line where those letters stand: the real uses, but also a comment in events.py, a log message in quotes, and longer names such as UserServiceError and OldUserService. Those extra lines are the false positives, and Claude has to read through all of them.
        #
        #   Good practice: Run a tool on a typical question and read what it returns, because every false match is text Claude must read and may take for an answer.
        #   Bad practice: Giving Claude only a plain text search for code questions: it sends back comments, log messages and longer names as matches (grep_files here).
        #
        #   Python's own tokenizer splits a file into names, strings and comments, so code can tell what the letters are on each line: what_it_is(source, name) gives every matching line its kind.
        if token.type == tokenize.NAME:
            # A name that is exactly `name` is a use, or the definition right after class or def; a longer name only holds the letters.
            kind = LONGER if token.string != name else DEFINITION if before in ("class", "def") else USE
        else:
            # Any other token that holds the letters is a comment, or text in quotes.
            kind = COMMENT if token.type == tokenize.COMMENT else QUOTED
        # A text in quotes can run over many lines, so each of its lines gets the kind; on a line with two kinds, the first in KINDS counts.
        for line, text in enumerate(token.string.split("\n"), token.start[0]):
            if name in text:
                kinds[line] = min(kinds.get(line, kind), kind, key=KINDS.index)
        # `before` keeps the name in front, so the next token knows whether it follows class or def.
        before = token.string if token.type == tokenize.NAME else ""
    return kinds


def sort_matches(matches: list[dict], name: str, files: dict[str, str]) -> dict[str, int]:
    """How many matches there are of each kind. A line without the name itself counts as "another text"."""
    counts = dict.fromkeys([*KINDS, "another text"], 0)
    for match in matches:
        file = match["file"]
        kinds = what_it_is(files[file], name) if file.endswith(".py") else {match["line"]: OTHER}
        counts[kinds.get(match["line"], "another text")] += 1
    return {kind: count for kind, count in counts.items() if count}
