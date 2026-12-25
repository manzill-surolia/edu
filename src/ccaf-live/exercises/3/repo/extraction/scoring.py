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

# wrong_fields(): the fields where a record differs from the person's label.
#   def wrong_fields(...)    makes a function with this name;
#                            correct_fields() in few_shot.py and the
#                            tests call it
#   found: dict | None       input: the record the model gave, or None
#                            when no record came back
#   gold: dict               input: the record a person wrote for the
#                            same paper, its label
#   fields: tuple[str, ...]  input: the fields to compare: SCORED,
#                            ("study_type", "published", ...)
#   -> list[str]             returns the names of the wrong fields,
#                            in the order of fields: ["sample_size"]
def wrong_fields(found: dict | None, gold: dict, fields: tuple[str, ...]) -> list[str]:
    # Step 2:

    # If there is no record at all (found is None), every field counts as wrong.
    if found is None:
        return list(fields)

    # We start an empty list for the fields that don't match.
    wrong = []

    # We go through the fields one at a time, in their order.
    for field in fields:
        # same(field, value, label) compares one field: null matches only null, and citations match in any order; if it doesn't match, we append the field.
        if not same(field, found[field], gold[field]):
            wrong.append(field)

    # We return the names of the fields that don't match.
    return wrong
