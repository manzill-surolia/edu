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


# We define what_it_is(): for every line of a Python file that holds the letters of name, it says what they are there, as a dict {line: kind} (-> dict[int, str]).
def what_it_is(source: str, name: str) -> dict[int, str]:
    # We start the dict kinds empty; it will map each line number to its kind.
    kinds: dict[int, str] = {}

    # before keeps the name or keyword in front of the current token; it starts as an empty text.
    before = ""

    # We go through the file token by token: io.StringIO lets tokenize.generate_tokens() read the text with readline, and it hands back names, strings, comments and the rest.
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        #   Good practice: Run a tool on a typical question and read what it returns, because every false match is text the model must read and may take for an answer.

        #   Bad practice: Giving the model only a plain text search for code questions: it sends back comments, log messages and longer names as matches (grep_files here).

        # Step 2:

        # If the token is a name (tokenize.NAME), we look at which kind of name it is.
        if token.type == tokenize.NAME:
            # A name that is exactly name is the definition right after class or def, or else a use; a longer name only holds the letters (two `if … else` in a row).
            kind = LONGER if token.string != name else DEFINITION if before in ("class", "def") else USE
        else:
            # Any other token is a comment (tokenize.COMMENT) or, if not, taken as text in quotes; only a token that holds the letters is kept below.
            kind = COMMENT if token.type == tokenize.COMMENT else QUOTED

        # A text in quotes can run over many lines, so we split the token at each line break and number its lines from token.start[0], the line where it starts.
        for line, text in enumerate(token.string.split("\n"), token.start[0]):
            # If the line holds the letters, we store its kind; when a line holds two kinds, min(..., key=KINDS.index) keeps the one that comes first in KINDS.
            if name in text:
                kinds[line] = min(kinds.get(line, kind), kind, key=KINDS.index)

        # We keep this token in before if it is a name, so the next token knows whether it follows class or def; any other token empties it.
        before = token.string if token.type == tokenize.NAME else ""

    # We return the dict of lines and their kinds.
    return kinds


def sort_matches(matches: list[dict], name: str, files: dict[str, str]) -> dict[str, int]:
    """How many matches there are of each kind. A line without the name itself counts as "another text"."""
    counts = dict.fromkeys([*KINDS, "another text"], 0)
    for match in matches:
        file = match["file"]
        kinds = what_it_is(files[file], name) if file.endswith(".py") else {match["line"]: OTHER}
        counts[kinds.get(match["line"], "another text")] += 1
    return {kind: count for kind, count in counts.items() if count}
