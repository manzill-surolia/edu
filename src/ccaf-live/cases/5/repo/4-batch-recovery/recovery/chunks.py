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


# We define chunks(): it cuts a file into `of` chunks between its functions, the same chunks every time, as a list of Chunk (-> list[Chunk]).
def chunks(source: str, of: int) -> list[Chunk]:
    # take_apart() gives the top of the file (imports, constants, helpers) and the public functions as (name, code) pairs.
    top, public = take_apart(source)

    # Each chunk needs at least one function, so `of` must be from 1 to the number of functions, else we raise a ValueError.
    if not 1 <= of <= len(public):
        raise ValueError(f"{len(public)} functions can't make {of} chunks")

    #   Good practice: Split input that is too long at natural boundaries (functions, sections), and repeat the shared context, such as imports, in every chunk.

    #   Bad practice: Cutting a file every N lines (split -l) splits functions in half, and the model can't write a test for code it never sees whole.

    # Step 5:

    # groups starts with one empty chunk; total is the length of all the functions' code (sum()); done counts the length placed so far.
    groups, total, done = [[]], sum(len(text) for _, text in public), 0

    # We go through the functions in order; enumerate() gives each one's place i.
    for i, piece in enumerate(public):
        # waiting is the number of chunks not started yet: each one needs a function.
        waiting = of - len(groups)

        # A new chunk starts when this one has its share of the text, or when the functions left are just enough for the empty ones: we append an empty list.
        if groups[-1] and waiting and (done >= total * len(groups) / of or len(public) - i <= waiting):
            groups.append([])

        # The function goes into the last chunk.
        groups[-1].append(piece)

        # We add the length of its code (piece[1]) to done.
        done += len(piece[1])

    # Every chunk gets the top of the file first, because all the functions need its imports and constants; the names go in a tuple (the brackets are a short for loop).
    return [Chunk(tuple(name for name, _ in group), top + "".join(text for _, text in group)) for group in groups]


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
