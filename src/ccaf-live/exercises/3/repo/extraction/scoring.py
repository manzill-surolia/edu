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


#   Good practice: score the model's output field by field against answers a person wrote, beside each document's layout, so you see which field and format fail.

#   Bad practice: one pass or fail per document: it says something broke, not which field the next example or prompt change has to fix.

# We define wrong_fields(): it compares a record (found) with the person's label (gold) and returns the names of the fields that don't match (-> list[str]).
def wrong_fields(found: dict | None, gold: dict, fields: tuple[str, ...]) -> list[str]:
    # Step 2:

    # If there is no record at all (found is None), every field counts as wrong.
    if found is None:
        return list(fields)

    # Otherwise same(field, value, label) compares each field, and we keep those that don't match: null matches only null, and citations match in any order (the brackets are a short for loop).
    return [f for f in fields if not same(f, found[f], gold[f])]
