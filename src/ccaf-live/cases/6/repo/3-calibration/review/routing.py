"""
Where a claim goes: on without a person, to a routine review, or to a
detailed one.

The weakest field and the claim type's threshold decide.
"""

from __future__ import annotations

from calibration.accuracy import gaps, weakest
from extraction.schema import FIELDS

AUTOMATIC, ROUTINE, DETAILED = "automatic", "routine review", "detailed review"
DETAILED_BELOW = 0.80  # the case study's line between the two reviews


def route(claim_type: str, record: dict, limits: dict[str, float | None]) -> tuple[str, str]:
    """(where the claim goes, why). Every doubt leads to a person; "automatic" is what is left."""
    fields = FIELDS.get(claim_type)
    if fields is None:
        return DETAILED, f"unknown claim type {claim_type!r}"
    if not record:
        return DETAILED, "no record"

    #   Good practice: let output skip a person only when its least-sure field clears its type's measured threshold, and send nulls, flags and unknown types to review.

    #   Bad practice: routing on a record's average confidence: one very sure field hides a doubtful amount, and the wrong claim goes through with no person looking.

    # Step 8:

    flags = ", ".join(map(str, record.get("flags") or []))
    # gaps(record, fields): a null has no value to work with, so a person looks in detail, however sure Claude was.
    if missing := gaps(record, fields):
        return DETAILED, f"{' and '.join(missing)} null" + (f" ({flags})" if flags else "")
    # weakest(record, fields) gives the field Claude is least sure of, and limits.get(claim_type) this type's threshold.
    (sure, name), limit = weakest(record, fields), limits.get(claim_type)
    # Under DETAILED_BELOW (0.80) the review is a detailed one, as in the case study.
    if sure < DETAILED_BELOW:
        return DETAILED, f"{name} {sure:.2f}"
    # A type without a measured threshold is never automatic: it gets a routine review.
    if limit is None:
        return ROUTINE, f"no threshold for {claim_type} claims"
    # Under the threshold, or with a flag: a routine review. Only what is left, AUTOMATIC, skips a person.
    if sure < limit or flags:
        return ROUTINE, f"{name} {sure:.2f}, needs {limit:.2f}" if sure < limit else flags
    return AUTOMATIC, ""
