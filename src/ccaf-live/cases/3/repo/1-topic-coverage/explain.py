"""Comment lines in a run's output, so that the run explains itself.

    say = explained({1: "Why step 1 happens.", 2: "Why step 2 happens."})
    say("[1] what the program did")

The first line that starts with [1] gets "# Why step 1 happens." above it. Every other line is printed as it is.
"""
from __future__ import annotations

import re
import textwrap


def explained(notes: dict[int, str], out=print):
    """A print() that puts a step's note above the first line that starts with the step's [number]."""
    waiting = dict(notes)

    def say(text: object = "") -> None:
        for line in str(text).split("\n"):
            step = re.match(r"\[(\d+)\]", line)
            if step and int(step[1]) in waiting:
                for part in textwrap.wrap(waiting.pop(int(step[1])), 46, break_on_hyphens=False):
                    out(f"# {part}")
            out(line)

    return say
