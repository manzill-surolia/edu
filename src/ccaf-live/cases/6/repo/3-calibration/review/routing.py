"""
C6.3 · Where a claim goes: on without a person, to a routine review, or to a detailed one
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

    # Step 8: A null has no value to work with, so a person looks, however sure Claude is. Then the weakest field
    # counts, against the threshold of this claim type. A type without a threshold is never automatic.
    flags = ", ".join(map(str, record.get("flags") or []))
    if missing := gaps(record, fields):
        return DETAILED, f"{' and '.join(missing)} null" + (f" ({flags})" if flags else "")
    (sure, name), limit = weakest(record, fields), limits.get(claim_type)
    if sure < DETAILED_BELOW:
        return DETAILED, f"{name} {sure:.2f}"
    if limit is None:
        return ROUTINE, f"no threshold for {claim_type} claims"
    if sure < limit or flags:
        return ROUTINE, f"{name} {sure:.2f}, needs {limit:.2f}" if sure < limit else flags
    return AUTOMATIC, ""
