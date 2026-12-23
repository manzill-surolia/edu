"""
Printing for a narrow terminal: wrapped text, and one tool call with the first lines of its result.
"""

from __future__ import annotations

import textwrap

WIDTH = 58


def quiet(line: str) -> None:
    """The default log: say nothing."""


def wrapped(words: str, first: str = "", indent: str = "      ") -> str:
    """Text wrapped to a narrow terminal, keeping its line breaks. `first` goes in front of it."""
    lines = []
    for line in words.splitlines() or [""]:
        lines.append(textwrap.fill(line, WIDTH, initial_indent=first, subsequent_indent=indent,
                                   break_on_hyphens=False))
        first = indent
    return "\n".join(lines)


def show(name: str, tool_input: dict, output: str, tag: str, limit: int = 6, say=print) -> None:
    """Print one tool call and the first lines of its result. `say` prints the line that starts with the tag."""
    call = f"{tag} {name}({', '.join(f'{k}={v!r}' for k, v in tool_input.items())})"
    if len(call) <= WIDTH:
        say(call)
    else:  # one argument per line, with multi-line text shown as text
        say(f"{tag} {name}")
        for key, value in tool_input.items():
            print(f"      {key}: " + str(value).replace("\n", "\n" + " " * (len(key) + 8)))
    lines = output.splitlines() or [""]
    for n, line in enumerate(lines[:limit]):
        print(("   -> " if n == 0 else "      ") + line)
    if len(lines) > limit:
        print(f"      ... {len(lines) - limit} more lines")
