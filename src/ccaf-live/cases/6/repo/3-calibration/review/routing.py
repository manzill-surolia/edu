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


# We define route(): it returns where the claim goes and why (-> tuple); every doubt leads to a person, and "automatic" is what is left.
def route(claim_type: str, record: dict, limits: dict[str, float | None]) -> tuple[str, str]:
    # We look up the claim type's fields in FIELDS with get(), which gives None for a type it doesn't know.
    fields = FIELDS.get(claim_type)

    # An unknown claim type goes to a DETAILED review, named in the reason (`!r` prints it the way Python writes it, with quotes).
    if fields is None:
        return DETAILED, f"unknown claim type {claim_type!r}"

    # An empty record (the model gave none) goes to a DETAILED review too.
    if not record:
        return DETAILED, "no record"

    #   Good practice: let output skip a person only when its least-sure field clears its type's measured threshold, and send nulls, flags and unknown types to review.

    #   Bad practice: routing on a record's average confidence: one very sure field hides a doubtful amount, and the wrong claim goes through with no person looking.

    # Step 8:

    # We join the record's flags into one text with ", " (map(str, ...) makes each a text; no flags gives an empty text).
    flags = ", ".join(map(str, record.get("flags") or []))

    # gaps(record, fields) lists the fields with no value (null or blank): a null has no value to work with, so a person looks in DETAILED review, however sure the model was.
    if missing := gaps(record, fields):
        return DETAILED, f"{' and '.join(missing)} null" + (f" ({flags})" if flags else "")

    # weakest(record, fields) gives the confidence and name of the field the model is least sure of, and limits.get(claim_type) this type's threshold.
    (sure, name), limit = weakest(record, fields), limits.get(claim_type)

    # Under DETAILED_BELOW (0.80) the review is a detailed one, as in the case study; the reason names the field and its confidence.
    if sure < DETAILED_BELOW:
        return DETAILED, f"{name} {sure:.2f}"

    # A type without a measured threshold is never automatic: it gets a ROUTINE review.
    if limit is None:
        return ROUTINE, f"no threshold for {claim_type} claims"

    # Under the threshold, or with a flag: a ROUTINE review, whose reason is the field against the threshold, or else the flags.
    if sure < limit or flags:
        return ROUTINE, f"{name} {sure:.2f}, needs {limit:.2f}" if sure < limit else flags

    # Only what is left, AUTOMATIC, skips a person.
    return AUTOMATIC, ""
