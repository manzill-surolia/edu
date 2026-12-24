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


def chunks(source: str, of: int) -> list[Chunk]:
    top, public = take_apart(source)
    if not 1 <= of <= len(public):
        raise ValueError(f"{len(public)} functions can't make {of} chunks")
    # Step 5: Chunk Large Files for Retry: cut each file between two functions, never after so many lines.
    #
    #   In the pretend run, prices/france_freight.py of pr-1064 has 4,496 tokens, and the window holds 4,000. Cutting it after a number of lines, as split -l does, can cut a function in two, and then no chunk holds it whole and no test can call it. Cut between functions, it becomes three chunks of about 1,700 tokens, area_01 to area_32 and so on, and each still has the imports and constants at the top.
    #
    #   Good practice: Split input that is too long at natural boundaries (functions, sections), and repeat the shared context, such as imports, in every chunk.
    #   Bad practice: Cutting a file every N lines (split -l) splits functions in half, and Claude can't write a test for code it never sees whole.
    #
    #   So take_apart(source) splits the file into its top and its public functions, and chunks(source, of) puts the functions into "of" chunks of about the same size.
    # groups holds the chunks being filled; total and done measure the functions' text, so the chunks come out about equal.
    groups, total, done = [[]], sum(len(text) for _, text in public), 0
    for i, piece in enumerate(public):
        # The chunks that are still empty: each one needs a function.
        waiting = of - len(groups)
        # A new chunk starts when this one has its share of the text, or when the functions left are just enough for the empty ones.
        if groups[-1] and waiting and (done >= total * len(groups) / of or len(public) - i <= waiting):
            groups.append([])
        groups[-1].append(piece)
        done += len(piece[1])
    # Every chunk gets the top of the file first, because all the functions need its imports and constants.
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
