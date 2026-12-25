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


# route(): decides where one claim goes, and says why. Every doubt leads to a person; "automatic" is what is left.
#   def route(...)      makes a function with this name; routed() in
#                       calibration/report.py runs it for each claim
#   claim_type: str     input: the claim's type: "vehicle"
#   record: dict        input: what the model gave: the fields, a
#                       "confidence" for each, and maybe "flags"
#   limits: dict[...]   input: each type's threshold, or None when
#                       it has none: {"medical": 0.92, "vehicle": None}
#   -> tuple[str, str]  returns two texts: where it goes, and why:
#                       ("routine review", "no threshold for ...")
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

    # We take the record's flags, or an empty list when it has none.
    #   record.get("flags")  the flags: ["amount_is_range"]; None if absent
    #   ... or []            an empty list when there are none
    flag_list = record.get("flags") or []

    # We start an empty list for the flags as texts.
    flag_texts = []

    # We go through the flags one at a time.
    for flag in flag_list:
        # We add the flag as a text, with str(): "amount_is_range".
        flag_texts.append(str(flag))

    # We join the flags into one text with ", " between them; no flags gives an empty text.
    flags = ", ".join(flag_texts)

    # gaps(record, fields) lists the fields with no value (null or blank): ["claimAmount"].
    missing = gaps(record, fields)

    # A null has no value to work with, so a person looks in a DETAILED review, however sure the model was.
    if missing:
        # We join the names of the missing fields with " and ": "claimAmount and dateOfLoss".
        missing_names = " and ".join(missing)

        # If the record has flags, the reason ends with them in brackets: " (amount_is_range)".
        if flags:
            flags_note = f" ({flags})"
        else:
            # If not, nothing is added to the reason.
            flags_note = ""

        # We return a DETAILED review, and the reason: "claimAmount null (amount_is_range)".
        return DETAILED, f"{missing_names} null" + flags_note

    # weakest(record, fields) gives the confidence and the name of the field the model is least sure of: (0.91, "claimAmount").
    sure, name = weakest(record, fields)

    # We look up this type's threshold with limits.get(claim_type): 0.92, or None when it has none.
    limit = limits.get(claim_type)

    # Under DETAILED_BELOW (0.80) the review is a detailed one, as in the case study; the reason names the field and its confidence.
    if sure < DETAILED_BELOW:
        return DETAILED, f"{name} {sure:.2f}"

    # A type without a measured threshold is never automatic: it gets a ROUTINE review.
    if limit is None:
        return ROUTINE, f"no threshold for {claim_type} claims"

    # Under the threshold: a ROUTINE review, whose reason is the field against the threshold: "claimAmount 0.91, needs 0.92".
    if sure < limit:
        return ROUTINE, f"{name} {sure:.2f}, needs {limit:.2f}"

    # Sure enough, but the model flagged a doubt: a ROUTINE review too, and the reason is the flags.
    if flags:
        return ROUTINE, flags

    # Only what is left, AUTOMATIC, skips a person.
    return AUTOMATIC, ""
