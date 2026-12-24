"""
Compares a record with its label, field by field.

  - review/accuracy.py uses the same comparison
    to measure accuracy by document type and field.
"""

from __future__ import annotations


def works(cited: list[dict]) -> list[tuple]:
    """Citations are a set: the order Claude lists them in doesn't matter."""
    return sorted((w["author"].casefold(), w["year"] or 0) for w in cited)


def same(field: str, value, label) -> bool:
    """Text matches without caring about capitals or a leading "the". null matches only null."""
    if value is None or label is None:
        return value is label
    if field == "cited_works":
        return works(value) == works(label)
    return str(value).casefold().removeprefix("the ") == str(label).casefold()


def wrong_fields(found: dict | None, gold: dict, fields: tuple[str, ...]) -> list[str]:
    # Step 2: Score each field against a record a person made, for documents with varied formats.
    #
    #   One pass or fail per paper only says that something went wrong. Without examples, bibliography-narrative's record could count the 140 typists who signed up instead of the 133 analysed, and list both entries of its reference list when the text cites only [2]: naming those two fields, beside the paper's formats, shows what the next example must teach.
    #
    #   Good practice: score Claude's output field by field against answers a person wrote, beside each document's layout, so you see which field and format fail.
    #   Bad practice: one pass or fail per document: it says something broke, not which field the next example or prompt change has to fix.
    #
    #   So every scored field is compared with the label, and the wrong ones are listed: wrong_fields(found, gold, fields) does it.
    # No record at all counts every scored field as wrong.
    if found is None:
        return list(fields)
    # Otherwise same(field, value, label) compares each field: null matches only null, and citations match as a set.
    return [f for f in fields if not same(f, found[f], gold[f])]
