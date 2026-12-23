"""Printing for a narrow terminal."""

import textwrap


def narrow(out=print):
    """A print() that wraps a long line, with the rest of it indented, and then hands it to `out`."""
    def show(line: str) -> None:
        out(textwrap.fill(line, width=58, subsequent_indent="      ", break_long_words=False, break_on_hyphens=False))

    return show
