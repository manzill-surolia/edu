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
        # Step 2: Sort each match of the text search by what it is.
        #   Why: the letters can stand in a comment, in quotes or a longer name.
        #   - Only a token that is exactly the name can be a use.
        #   - After class or def, it is the definition.
        if token.type == tokenize.NAME:
            kind = LONGER if token.string != name else DEFINITION if before in ("class", "def") else USE
        else:
            kind = COMMENT if token.type == tokenize.COMMENT else QUOTED
        for line, text in enumerate(token.string.split("\n"), token.start[0]):  # a text in quotes can have many lines
            if name in text:
                kinds[line] = min(kinds.get(line, kind), kind, key=KINDS.index)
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
