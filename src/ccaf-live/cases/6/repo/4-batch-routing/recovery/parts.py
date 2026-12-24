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


# We define split(): it returns the parts of a document as a list of texts, or the document itself when it is short enough.
def split(text: str) -> list[str]:
    # A text of MAX_PART_CHARS (3,000) characters or less is returned whole, as a list of one.
    if len(text) <= MAX_PART_CHARS:
        return [text]

    # partition("\n") cuts the text at its first line end: the first line, the line end itself (_), and the rest.
    first, _, rest = text.partition("\n")

    # A first line of 200 characters or less is the title and the rest the body; otherwise the title is "A long document" and the body the whole text.
    title, body = (first, rest) if len(first) <= 200 else ("A long document", text)

    # The room for a part's text: MAX_PART_CHARS minus the title and 40 characters for the line that says which part it is.
    room = MAX_PART_CHARS - len(title) - 40

    #   Good practice: split a document too long for one request between paragraphs, and head each part with its title and "part n of m", because the model reads each part alone.

    #   Bad practice: cutting at a fixed character count: an amount can land in one part and the words saying what it is in another, so neither part can be read right.

    # Step 7:

    # pieces holds the parts' texts; it starts with one empty part.
    pieces = [""]

    # paragraphs(body, room) yields the paragraphs, and cuts only one that is longer than a whole part, at its line ends.
    for paragraph in paragraphs(body.strip(), room):
        # A paragraph that would make the current part (pieces[-1], the last one) too long, with the 2 characters of the empty line, starts a new part.
        if pieces[-1] and len(pieces[-1]) + len(paragraph) + 2 > room:
            pieces.append("")

        # Then it joins the current part, after an empty line; strip("\n") removes the line ends at the start of a new part.
        pieces[-1] = f"{pieces[-1]}\n\n{paragraph}".strip("\n")

    # Every part starts with the title and "(part n of m)", since the model sees each part on its own; enumerate(pieces, 1) counts from 1.
    return [f"{title}\n(part {n} of {len(pieces)})\n\n{piece}" for n, piece in enumerate(pieces, 1)]


def join(records: list[dict]) -> tuple[dict, list[str]]:
    """(one record from the records of the parts, the fields in which two parts disagree)."""
    values = {name: [r[name] for r in records if r[name] is not None] for name in FIELDS}
    return ({name: found[0] if found else None for name, found in values.items()},
            [name for name, found in values.items() if any(value != found[0] for value in found)])
