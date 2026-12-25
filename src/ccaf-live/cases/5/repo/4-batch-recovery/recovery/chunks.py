"""
Cut a long file into chunks: between two functions, never inside one.

  chunks(source, 3)    the file in three chunks; the same file and
                       number always give the same chunks
  split(source, fits)  how many chunks make all of them fit;
                       0 when no cut helps
"""

from __future__ import annotations

import ast
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Chunk:
    names: tuple[str, ...]  # the public functions in it
    text: str


def take_apart(source: str) -> tuple[str, list[tuple[str, str]]]:
    """(the top, [(name, code)]): a public function or class is one piece, with the comments above it. All the rest is
    the top: imports, constants, helpers whose name starts with _."""
    lines = [line + "\n" for line in source.split("\n")]  # ast counts these lines; splitlines() would find more
    top, public, start = "", [], 0
    for node in ast.parse(source).body:
        text, start = "".join(lines[start:node.end_lineno]), max(start, node.end_lineno)
        named = isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not node.name.startswith("_")
        if named:
            public.append((node.name, text))
        else:
            top += text
    return top, public


# chunks(): cuts a file into `of` chunks between its functions, the same chunks every time.
#   def chunks(...)  makes a function with this name; Night.request()
#                    and split() call it, and run.py to show the chunks
#   source: str      input: the whole file, prices/france_freight.py
#                    of pull request 1064, with 95 functions
#   of: int          input: how many chunks to make, 3
#   -> list[Chunk]   returns the chunks in order; each has the names of
#                    its functions and its text, the top of the file
#                    first
def chunks(source: str, of: int) -> list[Chunk]:
    # We call take_apart(): it gives the top of the file (imports, constants, helpers) and the public functions as (name, code) pairs.
    #   top, public  fills two names from the pair it returns
    top, public = take_apart(source)

    # If `of` is not from 1 to the number of functions, we raise a ValueError: each chunk needs at least one function.
    #   1 <= of <= len(public)  True when of is from 1 to 95
    if not 1 <= of <= len(public):
        raise ValueError(f"{len(public)} functions can't make {of} chunks")

    #   Good practice: Split input that is too long at natural boundaries (functions, sections), and repeat the shared context, such as imports, in every chunk.

    #   Bad practice: Cutting a file every N lines (split -l) splits functions in half, and the model can't write a test for code it never sees whole.

    # Step 5:

    # We start groups as a list with one empty chunk in it: the functions of the first chunk go there.
    groups = [[]]

    # We start an empty list for the length of each function's code.
    lengths = []

    # We go through the functions, a (name, code) pair each; _ is the name, which we don't need here.
    for _, text in public:
        # We add the length of its code, len(text), to lengths.
        lengths.append(len(text))

    # We add the lengths up with sum(): total is the length of all the functions' code.
    total = sum(lengths)

    # We start done at 0: it counts the length of the code placed in chunks so far.
    done = 0

    # We go through the functions in order; enumerate() gives each one's place i, from 0.
    for i, piece in enumerate(public):
        # We work out waiting: the number of chunks not started yet, each of which still needs a function.
        waiting = of - len(groups)

        # If the last chunk has a function and one is still waiting, we start a new chunk (an empty list) when this one has its share, or when the functions left are just enough for the waiting chunks.
        #   groups[-1]                  the last chunk: True when not empty
        #   done >= total * ...         the chunks so far have their share
        #   len(public) - i <= waiting  the functions left only just fill
        #                               the chunks not started yet
        if groups[-1] and waiting and (done >= total * len(groups) / of or len(public) - i <= waiting):
            groups.append([])

        # We put the function, its (name, code) pair, into the last chunk.
        groups[-1].append(piece)

        # We add the length of its code (piece[1]) to done.
        done += len(piece[1])

    # We start an empty list for the chunks we return.
    made = []

    # We go through the groups, one chunk's functions each.
    for group in groups:
        # We start an empty list for the names of this chunk's functions.
        names = []

        # We go through the chunk's (name, code) pairs; _ is the code, not needed here.
        for name, _ in group:
            # We add the function's name to names.
            names.append(name)

        # We start an empty list for the code of this chunk's functions.
        texts = []

        # We go through the chunk's (name, code) pairs again; _ is the name this time.
        for _, text in group:
            # We add the function's code to texts.
            texts.append(text)

        # We make the Chunk: the names as a tuple, and the top of the file first, because all the functions need its imports and constants.
        #   tuple(names)          the names, fixed: ("area_01", ...)
        #   top + "".join(texts)  the top, then the functions' code, one
        #                         after another
        chunk = Chunk(tuple(names), top + "".join(texts))

        # We append the chunk to made.
        made.append(chunk)

    # We return the chunks, in order.
    return made


def split(source: str, fits: Callable[[str, int, int], bool], least: int = 2) -> int:
    """`fits(text, chunk, of)` says whether one chunk is short enough. Start at `least`: fewer can't be enough. 0 means
    that a person has to cut this file."""
    try:
        top, public = take_apart(source)
    except (SyntaxError, ValueError):
        return 0  # not Python
    if len(public) < 2 or not fits(top + max((text for _, text in public), key=len), 1, len(public)):
        return 0  # one function alone is too long already
    for of in range(max(least, 2), len(public) + 1):
        if all(fits(chunk.text, k, of) for k, chunk in enumerate(chunks(source, of), 1)):
            return of
    return 0
