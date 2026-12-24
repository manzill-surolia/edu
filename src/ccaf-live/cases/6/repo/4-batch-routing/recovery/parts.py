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

    # Step 7: Cut the document between paragraphs, never inside one.
    #   Why: a value stays next to the words that explain it.
    #   - Every part begins with the document's title and its number:
    #     Claude sees each part alone and must know what it belongs to.
    pieces = [""]
    for paragraph in paragraphs(body.strip(), room):
        if pieces[-1] and len(pieces[-1]) + len(paragraph) + 2 > room:
            pieces.append("")
        pieces[-1] = f"{pieces[-1]}\n\n{paragraph}".strip("\n")
    return [f"{title}\n(part {n} of {len(pieces)})\n\n{piece}" for n, piece in enumerate(pieces, 1)]


def join(records: list[dict]) -> tuple[dict, list[str]]:
    """(one record from the records of the parts, the fields in which two parts disagree)."""
    values = {name: [r[name] for r in records if r[name] is not None] for name in FIELDS}
    return ({name: found[0] if found else None for name, found in values.items()},
            [name for name, found in values.items() if any(value != found[0] for value in found)])
