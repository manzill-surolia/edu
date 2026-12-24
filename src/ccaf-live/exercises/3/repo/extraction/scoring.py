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
    # Step 2: Score field by field against a record a person made.
    #   Why: "which field, in which format" says what to show next.
    #   - One pass/fail per paper would not tell you that.
    if found is None:
        return list(fields)
    return [f for f in fields if not same(f, found[f], gold[f])]
