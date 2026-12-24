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
    # Step 6: Check that the fields the paper leaves out stay null.
    #   Why: a value there was invented or taken from outside knowledge.
    #   - The label says which fields the paper leaves out.
    return [f for f in absent_fields(gold) if found[f] is not None]


def flat(text: str) -> str:
    """One line, no capitals, and "1,204" as 1204: so the same value is found however the paper writes it."""
    return re.sub(r"(?<=\d),(?=\d{3}\b)", "", " ".join(text.casefold().split()))


def not_in_source(found: dict, document: str) -> list[str]:
    """Fields whose value can't be found in the document: the sign of an invented value."""
    text = flat(document)

    def has(value) -> bool:
        return re.search(rf"(?<!\w){re.escape(flat(str(value)))}(?!\w)", text) is not None

    # Step 7: Check that every value can be found in the paper's text.
    #   Why: it catches invented values, and it needs no labels.
    #   - study_type can't be checked this way: its values are our labels.
    plain = ("title", "study_type_detail", "sample_size", "funder", "doi")
    missing = [f for f in plain if found[f] is not None and not has(found[f])]
    if found["published"] is not None and not has_date(found["published"], has):
        missing.append("published")
    if not all(has(w["author"]) and (w["year"] is None or has(w["year"])) for w in found["cited_works"]):
        missing.append("cited_works")
    return missing


def has_date(date: str, has) -> bool:
    """"2024-03" is in the text as "March 2024" or "Mar 2024", so look for the month and the year."""
    year, month = re.search(r"\d{4}", date), re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", date)
    names = [month_name[int(month[1])], month_abbr[int(month[1])]] if month else []
    return has(date) or bool(year and has(year.group()) and (not month or any(map(has, names))))
