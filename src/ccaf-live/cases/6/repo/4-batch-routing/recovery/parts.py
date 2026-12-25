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


# split(): cuts a document that is too long into parts, between paragraphs; a short one comes back whole.
#   def split(...)  makes a function with this name; next_requests() in
#                   recovery/next_step.py and show_before() in
#                   routing/day.py call it
#   text: str       input: the document, such as the 6,482 characters of
#                   CLM-4103
#   -> list[str]    returns the parts' texts: three for CLM-4103, one for
#                   a short claim
def split(text: str) -> list[str]:
    # If the text has MAX_PART_CHARS (3,000) characters or less, we return it whole, as a list of one.
    if len(text) <= MAX_PART_CHARS:
        return [text]

    # We cut the text at its first line end with partition("\n"): the first line, the line end itself (_), and the rest.
    #   first, _, rest = ...  fills three names from the three pieces
    #   _                     the line end itself, which nobody reads
    first, _, rest = text.partition("\n")

    # If the first line has 200 characters or less, it is a title: "Claim CLM-4103 · North Quay Cold Storage".
    if len(first) <= 200:
        # We take the first line as the title.
        title = first

        # We take the rest of the text as the body.
        body = rest
    else:
        # If not, the first line is too long to repeat in every part, so we use a short title of our own.
        title = "A long document"

        # We take the whole text as the body.
        body = text

    # We work out the room for a part's text: MAX_PART_CHARS minus the title and 40 characters for the line that says which part it is.
    room = MAX_PART_CHARS - len(title) - 40

    #   Good practice: split a document too long for one request between paragraphs, and head each part with its title and "part n of m", because the model reads each part alone.

    #   Bad practice: cutting at a fixed character count: an amount can land in one part and the words saying what it is in another, so neither part can be read right.

    # Step 7:

    # pieces holds the parts' texts; it starts with one empty part.
    pieces = [""]

    # We go through the paragraphs that paragraphs() yields; it cuts only a paragraph longer than a whole part, at its line ends.
    #   body.strip()           the body without empty lines at its ends
    #   paragraphs(..., room)  yields the paragraphs, none longer than room
    for paragraph in paragraphs(body.strip(), room):
        # If this paragraph would make the current part too long, with the 2 characters of the empty line, we start a new, empty part.
        #   pieces[-1]               the current part: the last one
        #   pieces[-1] and ...       an empty part takes any paragraph
        #   len(...) + len(...) + 2  the part's length with the paragraph
        #   > room                   more than a part may hold
        if pieces[-1] and len(pieces[-1]) + len(paragraph) + 2 > room:
            pieces.append("")

        # We add the paragraph to the current part, after an empty line (an f-string).
        #   f"{pieces[-1]}\n\n{paragraph}"  the part, an empty line, then
        #                                   the paragraph
        #   .strip("\n")                    takes off the line ends at the
        #                                   start of a new, empty part
        pieces[-1] = f"{pieces[-1]}\n\n{paragraph}".strip("\n")

    # We return every part headed with the title and "(part n of m)", since the model sees each part on its own (the brackets are a short for loop).
    #   enumerate(pieces, 1)  each part with its number, counted from 1
    #   for n, piece in ...   n is the number, piece the part's text
    #   {len(pieces)}         how many parts there are: 3 for CLM-4103
    return [f"{title}\n(part {n} of {len(pieces)})\n\n{piece}" for n, piece in enumerate(pieces, 1)]


def join(records: list[dict]) -> tuple[dict, list[str]]:
    """(one record from the records of the parts, the fields in which two parts disagree)."""
    values = {name: [r[name] for r in records if r[name] is not None] for name in FIELDS}
    return ({name: found[0] if found else None for name, found in values.items()},
            [name for name, found in values.items() if any(value != found[0] for value in found)])
