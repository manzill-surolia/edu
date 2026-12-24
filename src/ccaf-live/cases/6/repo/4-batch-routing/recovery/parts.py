"""
Cut a document that is too long, and make one record of its parts.

MAX_PART_CHARS is small, so that a short file shows the cut.
  - For real files set it just below what your model takes in one
    request.
  - Every cut is a place where two things that belong together can be
    separated.
"""

from __future__ import annotations

import re

from extraction.request import FIELDS

MAX_PART_CHARS = 3_000


def paragraphs(body: str, room: int):
    """The paragraphs, none longer than `room`. A longer one is cut at its line ends, a longer line wherever it has to be."""
    for paragraph in re.split(r"\n\s*\n", body):
        if len(paragraph) <= room:
            yield paragraph
        else:
            for line in paragraph.split("\n"):
                yield from (line[i:i + room] for i in range(0, len(line), room))


def split(text: str) -> list[str]:
    """The parts of a document, or the document itself when it is short enough."""
    if len(text) <= MAX_PART_CHARS:
        return [text]
    first, _, rest = text.partition("\n")
    title, body = (first, rest) if len(first) <= 200 else ("A long document", text)
    room = MAX_PART_CHARS - len(title) - 40  # 40 for the line that says which part it is

    # Step 7: Chunk oversized documents between paragraphs, never inside one.
    #
    #   CLM-4103 runs to 6,482 characters, more than MAX_PART_CHARS, and a cut inside a paragraph could leave an amount in one part and the words that say what it is in the other; each part is also read alone, so it must say what it belongs to.
    #
    #   Good practice: split a document too long for one request between paragraphs, and head each part with its title and "part n of m", because Claude reads each part alone.
    #   Bad practice: cutting at a fixed character count: an amount can land in one part and the words saying what it is in another, so neither part can be read right.
    #
    #   So whole paragraphs are packed into parts of at most MAX_PART_CHARS, each part headed by the document's title and its number: split(text) returns the parts, or the text itself when it is short enough.
    pieces = [""]
    # paragraphs(body, room) yields the paragraphs, and cuts only one that is longer than a whole part, at its line ends.
    for paragraph in paragraphs(body.strip(), room):
        # A paragraph that would make the current part too long starts a new part.
        if pieces[-1] and len(pieces[-1]) + len(paragraph) + 2 > room:
            pieces.append("")
        # Then it joins the current part, after an empty line.
        pieces[-1] = f"{pieces[-1]}\n\n{paragraph}".strip("\n")
    # Every part starts with the title and "(part n of m)", since Claude sees each part on its own.
    return [f"{title}\n(part {n} of {len(pieces)})\n\n{piece}" for n, piece in enumerate(pieces, 1)]


def join(records: list[dict]) -> tuple[dict, list[str]]:
    """(one record from the records of the parts, the fields in which two parts disagree)."""
    values = {name: [r[name] for r in records if r[name] is not None] for name in FIELDS}
    return ({name: found[0] if found else None for name, found in values.items()},
            [name for name, found in values.items() if any(value != found[0] for value in found)])
