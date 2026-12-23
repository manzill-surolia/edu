"""Printing for a narrow terminal."""

import textwrap


def show(line: str) -> None:
    """Print a long line wrapped, with the rest of it indented."""
    print(textwrap.fill(line, width=58, subsequent_indent="      ", break_long_words=False, break_on_hyphens=False))
