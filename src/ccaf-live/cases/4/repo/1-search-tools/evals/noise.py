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


# what_it_is(): for every line of a Python file that holds the letters of name, says what they are there.
#   def what_it_is(...)  makes a function with this name; sort_matches()
#                        below and tests/test_search_tools.py run it
#   source: str          input: the text of a Python file of the codebase
#   name: str            input: the letters to look for, "UserService"
#   -> dict[int, str]    returns a dict: line number -> kind; for
#                        teamcal/sign_in.py {4: "uses in code", 8: ...}
def what_it_is(source: str, name: str) -> dict[int, str]:
    # We start the dict kinds empty; it will map each line number to its kind.
    kinds: dict[int, str] = {}

    # before keeps the name or keyword in front of the current token; it starts as an empty text.
    before = ""

    # We go through the file token by token: tokenize.generate_tokens() hands back names, strings, comments and the rest.
    #   io.StringIO(source)       the text, read as if it were a file
    #   .readline                 gives that file's lines one at a time
    #   tokenize.generate_tokens  cuts the lines into tokens
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        #   Good practice: Run a tool on a typical question and read what it returns, because every false match is text the model must read and may take for an answer.

        #   Bad practice: Giving the model only a plain text search for code questions: it sends back comments, log messages and longer names as matches (grep_files here).

        # Step 2:

        # If the token is a name (tokenize.NAME), we look at which kind of name it is.
        if token.type == tokenize.NAME:
            # If the name is not exactly name, it only holds the letters: it is part of a longer name.
            if token.string != name:
                kind = LONGER

            # If the name comes right after class or def, it is the definition.
            elif before in ("class", "def"):
                kind = DEFINITION

            # Any other name that is exactly name is a use.
            else:
                kind = USE

        # If the token is a comment (tokenize.COMMENT), we mark it as a comment.
        elif token.type == tokenize.COMMENT:
            kind = COMMENT

        # Any other token is taken as text in quotes; only a token that holds the letters is kept below.
        else:
            kind = QUOTED

        # A text in quotes can run over many lines, so we split the token at each line break and number its lines from the line where it starts.
        #   token.string.split("\n")  the token's text, one item per line
        #   enumerate(..., ...)       numbers the items, from the second
        #                             input up: 4, 5, ...
        #   token.start[0]            the line where the token starts
        #   for line, text in ...     line is the number, text its piece
        for line, text in enumerate(token.string.split("\n"), token.start[0]):
            # If the line holds the letters, we store its kind; when a line holds two kinds, the one that comes first in KINDS wins.
            #   kinds.get(line, kind)  the kind stored so far, or this one
            #   min(..., kind, ...)    the smaller of the two
            #   key=KINDS.index        smaller means earlier in KINDS
            if name in text:
                kinds[line] = min(kinds.get(line, kind), kind, key=KINDS.index)

        # If this token is a name, we keep it in before, so the next token knows whether it follows class or def.
        if token.type == tokenize.NAME:
            before = token.string
        else:
            # Any other token empties before: only the token right in front counts.
            before = ""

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
