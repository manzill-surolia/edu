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


def filled_gaps(found: dict, gold: dict) -> list[str]:
    # Step 6: Process documents where some fields are absent and verify the model returns null.
    #
    #   The test papers leave things out on purpose: light-trial gives no sample size, funder or DOI, and nap-diary no month, funder or DOI. A person wrote the right record for each in labels.json, with null where the text says nothing, so a value Claude puts in one of those fields can't have come from the paper: it was guessed, or taken from outside knowledge.
    #
    #   Good practice: include test documents that leave facts out, and check that Claude returns null there; a value in such a field was guessed or came from outside knowledge.
    #   Bad practice: testing only documents that state every fact: you never learn whether Claude fills a gap with a guess until real documents with gaps arrive.
    #
    #   So Claude's record is compared with the label, gap by gap, and every gap that is not null is listed: filled_gaps(found, gold) does it.
    # absent_fields(gold) names the optional fields the label leaves null; each of them that holds a value in found is listed.
    return [f for f in absent_fields(gold) if found[f] is not None]


def flat(text: str) -> str:
    """One line, no capitals, and "1,204" as 1204: so the same value is found however the paper writes it."""
    return re.sub(r"(?<=\d),(?=\d{3}\b)", "", " ".join(text.casefold().split()))


def not_in_source(found: dict, document: str) -> list[str]:
    """Fields whose value can't be found in the document: the sign of an invented value."""
    text = flat(document)

    def has(value) -> bool:
        return re.search(rf"(?<!\w){re.escape(flat(str(value)))}(?!\w)", text) is not None

    # Step 7: Guard against fabricating values: every value in the record must be found in the paper's text.
    #
    #   Labels exist only for the papers a person checked, so filled_gaps can't run on new ones. But a value Claude gives must stand somewhere in the text: if the record says light-trial had 120 people and "120" is nowhere in the paper, it was made up. This finds invented values, not wrong ones: a paper that enrolled 95 and analysed 89 holds both numbers.
    #
    #   Good practice: check in code that every value Claude copies from a document stands in its text, so a made-up number is caught even on documents nobody has labelled.
    #   Bad practice: trusting a value because it looks plausible: a sample size of 120 that stands nowhere in the paper goes into the database unchecked.
    #
    #   So flat(text) writes the text and each value the same way (one line, lower case, 1,204 as 1204), each value is looked for in the text, and the fields that can't be found are returned: not_in_source(found, document) does it.
    # The fields Claude copies from the text; study_type is left out, since its values are our own labels, not the paper's words.
    plain = ("title", "study_type_detail", "sample_size", "funder", "doi")
    missing = [f for f in plain if found[f] is not None and not has(found[f])]
    # A month like 2024-03 stands in the text as "March 2024", so has_date(date, has) looks for the month's name and the year.
    if found["published"] is not None and not has_date(found["published"], has):
        missing.append("published")
    # Each cited work's author, and its year when it has one, must be in the text too.
    if not all(has(w["author"]) and (w["year"] is None or has(w["year"])) for w in found["cited_works"]):
        missing.append("cited_works")
    return missing


def has_date(date: str, has) -> bool:
    """"2024-03" is in the text as "March 2024" or "Mar 2024", so look for the month and the year."""
    year, month = re.search(r"\d{4}", date), re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", date)
    names = [month_name[int(month[1])], month_abbr[int(month[1])]] if month else []
    return has(date) or bool(year and has(year.group()) and (not month or any(map(has, names))))
