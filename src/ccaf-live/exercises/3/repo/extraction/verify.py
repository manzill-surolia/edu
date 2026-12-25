"""
Two checks on a record: gaps stay null, every value is in the paper.

  - The first needs a label, so it is for testing.
  - The second needs only the paper, so it runs on every new paper too.
  - It finds invented values, not wrong ones: a paper that enrolled 95
    and analysed 89 people contains both numbers.
  - A number in words ("thirty-one") or a date like 03/2024 is not
    found, so it is reported as invented although it is right.
"""

from __future__ import annotations

import re
from calendar import month_abbr, month_name

from schemas.study_record import OPTIONAL


def absent_fields(gold: dict) -> list[str]:
    """The optional fields this paper does not state, according to its label."""
    return [f for f in OPTIONAL if gold[f] is None]


#   Good practice: include test documents that leave facts out, and check that the model returns null there; a value in such a field was guessed or came from outside knowledge.

#   Bad practice: testing only documents that state every fact: you never learn whether the model fills a gap with a guess until real documents with gaps arrive.

# filled_gaps(): the fields the paper leaves out but the record filled in.
#   def filled_gaps(...)  makes a function with this name; main() in
#                         extract.py calls it for each paper
#   found: dict           input: the record the model gave
#   gold: dict            input: the person's label for the same paper;
#                         None in it means the paper does not say it
#   -> list[str]          returns the names of those fields: ["funder"]
def filled_gaps(found: dict, gold: dict) -> list[str]:
    # Step 6:

    # absent_fields(gold) lists the optional fields the paper does not state: for light-trial, sample_size, funder and doi.
    gaps = absent_fields(gold)

    # We start an empty list for the gaps that the record filled in.
    filled = []

    # We go through those fields one at a time, in their order.
    for field in gaps:
        # If found has a value here (not None), we append the field: the paper does not state it, so the value was guessed.
        if found[field] is not None:
            filled.append(field)

    # We return the gaps that were filled in.
    return filled


def flat(text: str) -> str:
    """One line, no capitals, and "1,204" as 1204: so the same value is found however the paper writes it."""
    return re.sub(r"(?<=\d),(?=\d{3}\b)", "", " ".join(text.casefold().split()))


# not_in_source(): the fields whose value can't be found in the paper.
#   def not_in_source(...)  makes a function with this name; main() in
#                           extract.py calls it for each paper
#   found: dict             input: the record the model gave
#   document: str           input: the paper's text, as the model read it
#   -> list[str]            returns the names of those fields, the sign of
#                           an invented value: ["sample_size", "published"]
def not_in_source(found: dict, document: str) -> list[str]:
    # flat(text) puts the paper on one line, in small letters, with "1,204" written as 1204, so a value is found however the paper writes it.
    text = flat(document)

    # has(): tells whether one value stands in the text as a whole word.
    #   def has(...)  makes a function inside this one; it can read text
    #   value         input: a value of the record: 84, or "Okafor"
    #   -> bool       returns True when the value is in the text
    def has(value) -> bool:
        # We turn the value into text with str(): 84 becomes "84".
        value_as_text = str(value)

        # flat() writes it the way the paper's text was written: one line, small letters, no comma in "1,204".
        flat_value = flat(value_as_text)

        # re.escape() makes a dot or a bracket in it a plain character, so "10.5555/demo.desk" matches only itself.
        escaped = re.escape(flat_value)

        # We build the pattern: the value with no letter, digit or _ touching it, so 84 is not found inside 184.
        #   rf"..."  a raw f-string: a backslash stays, {escaped} is filled
        #   (?<!\w)  no letter, digit or _ just before the value
        #   (?!\w)   no letter, digit or _ just after it
        pattern = rf"(?<!\w){escaped}(?!\w)"

        # re.search() looks for the pattern anywhere in the text; it gives a match, or None.
        match = re.search(pattern, text)

        # We return True when there is a match.
        return match is not None

    #   Good practice: check in code that every value the model copies from a document stands in its text, so a made-up number is caught even on documents nobody has labelled.

    #   Bad practice: trusting a value because it looks plausible: a sample size of 120 that stands nowhere in the paper goes into the database unchecked.

    # Step 7:

    # These fields are checked as they are: their value must stand in the text.
    plain = ("title", "study_type_detail", "sample_size", "funder", "doi")

    # We start an empty list for the fields whose value is not in the text.
    missing = []

    # We go through the plain fields one at a time, in their order.
    for field in plain:
        # If the field is None, the record says the paper doesn't state it: there is nothing to look for, so we go on to the next field.
        if found[field] is None:
            continue

        # If has() does not find the value in the text, it was invented: we append the field.
        if not has(found[field]):
            missing.append(field)

    # A month like 2024-03 stands in the text as "March 2024", so has_date(date, has) looks for it as written, or for the year and the month's name ("March" or "Mar"); if neither, we append published.
    if found["published"] is not None and not has_date(found["published"], has):
        missing.append("published")

    # We go through the cited works one at a time: each author, and each year a work has, must be in the text too.
    for work in found["cited_works"]:
        # If has() does not find the author, we append cited_works and stop: one missing value is enough.
        if not has(work["author"]):
            missing.append("cited_works")
            break

        # If the work has a year and has() does not find it, we append cited_works and stop.
        if work["year"] is not None and not has(work["year"]):
            missing.append("cited_works")
            break

    # We return the names of the fields not found in the paper.
    return missing


def has_date(date: str, has) -> bool:
    """"2024-03" is in the text as "March 2024" or "Mar 2024", so look for the month and the year."""
    year, month = re.search(r"\d{4}", date), re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", date)
    names = [month_name[int(month[1])], month_abbr[int(month[1])]] if month else []
    return has(date) or bool(year and has(year.group()) and (not month or any(map(has, names))))
