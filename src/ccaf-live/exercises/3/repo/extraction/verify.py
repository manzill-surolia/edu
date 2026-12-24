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

# We define filled_gaps(): it returns the fields the label (gold) marks as not in the paper but the record (found) still filled (-> list[str]).
def filled_gaps(found: dict, gold: dict) -> list[str]:
    # Step 6:

    # absent_fields(gold) lists the optional fields the paper does not state; we keep those whose value in found is not None (the brackets are a short for loop).
    return [f for f in absent_fields(gold) if found[f] is not None]


def flat(text: str) -> str:
    """One line, no capitals, and "1,204" as 1204: so the same value is found however the paper writes it."""
    return re.sub(r"(?<=\d),(?=\d{3}\b)", "", " ".join(text.casefold().split()))


# We define not_in_source(): it returns the fields of a record (found) whose value can't be found in the paper (document), the sign of an invented value (-> list[str]).
def not_in_source(found: dict, document: str) -> list[str]:
    # flat(text) puts the paper on one line, in small letters, with "1,204" written as 1204, so a value is found however the paper writes it.
    text = flat(document)

    # We define has(): it tells (-> bool) whether a value, flattened the same way, stands in the text as a whole word: (?<!\w) and (?!\w) mean no letter, digit or _ touches it.
    def has(value) -> bool:
        # re.search() looks for the value in the text (re.escape makes a dot or bracket in it a plain character); a match means it is there.
        return re.search(rf"(?<!\w){re.escape(flat(str(value)))}(?!\w)", text) is not None

    #   Good practice: check in code that every value the model copies from a document stands in its text, so a made-up number is caught even on documents nobody has labelled.

    #   Bad practice: trusting a value because it looks plausible: a sample size of 120 that stands nowhere in the paper goes into the database unchecked.

    # Step 7:

    # These fields are checked as they are: their value must stand in the text.
    plain = ("title", "study_type_detail", "sample_size", "funder", "doi")

    # We keep the plain fields that have a value which has(value) does not find in the text (the brackets are a short for loop).
    missing = [f for f in plain if found[f] is not None and not has(found[f])]

    # A month like 2024-03 stands in the text as "March 2024", so has_date(date, has) looks for the date as written, or the year and the month's name ("March" or "Mar"); if neither, we append published.
    if found["published"] is not None and not has_date(found["published"], has):
        missing.append("published")

    # Each cited work's author, and its year when it has one, must be in the text too; if all() finds one that isn't, we append cited_works.
    if not all(has(w["author"]) and (w["year"] is None or has(w["year"])) for w in found["cited_works"]):
        missing.append("cited_works")

    # We return the names of the fields not found in the paper.
    return missing


def has_date(date: str, has) -> bool:
    """"2024-03" is in the text as "March 2024" or "Mar 2024", so look for the month and the year."""
    year, month = re.search(r"\d{4}", date), re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", date)
    names = [month_name[int(month[1])], month_abbr[int(month[1])]] if month else []
    return has(date) or bool(year and has(year.group()) and (not month or any(map(has, names))))
