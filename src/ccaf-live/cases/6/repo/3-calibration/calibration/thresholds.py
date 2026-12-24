"""
How sure Claude must be, worked out per claim type from labelled claims.

Nobody types a threshold in.
  - It belongs to one prompt, one model and one kind of document.
  - When one of them changes, the labelled claims are extracted again
    and the threshold is worked out again.
"""

from __future__ import annotations

from calibration.accuracy import gaps, weakest, wrong_fields
from claims.reader import Labelled

TARGET = 0.98  # how many of the claims that no person sees have to be right
MIN_CLAIMS = 20  # with fewer labelled claims at or above it, a threshold is luck. Real projects want hundreds


def complete(claim: Labelled) -> bool:
    """A claim with a null goes to a person anyway, so it says nothing about a threshold."""
    return not gaps(claim.record, claim.truth)


#   Good practice: set the confidence at which output skips review from labelled examples, per type, and send everything to a person when no threshold reaches your target.

#   Bad practice: typing in one threshold for every type, as OLD_THRESHOLD (0.90) does: where higher confidence isn't right more often, wrong results go through.

# We define threshold(): it works out the confidence from which a claim of one type may go on alone (-> float), or None when there is none.
def threshold(claims: list[Labelled]) -> float | None:
    # Step 5:

    # For each complete claim (no null) we keep a pair: the confidence of its weakest field, and True when no field is wrong (the brackets are a short for loop).
    rows = [(weakest(claim.record, claim.truth)[0], not wrong_fields(claim)) for claim in claims if complete(claim)]

    # We try each confidence that occurs as a limit, from the lowest up (sorted on a set, so each value once).
    for limit in sorted({sure for sure, _ in rows}):
        # We keep, for the claims at or above the limit, whether each is right.
        above = [right for sure, right in rows if sure >= limit]

        # The first limit with at least MIN_CLAIMS (20) claims at or above it, and TARGET (98%) of them right, is returned (sum counts the True values).
        if len(above) >= MIN_CLAIMS and sum(above) / len(above) >= TARGET:
            return limit

    # No limit works, with too few claims or sure ones wrong too, so we return None: no claim of this type goes on alone.
    return None


def thresholds(labelled: dict[str, list[Labelled]]) -> dict[str, float | None]:
    return {kind: threshold(claims) for kind, claims in labelled.items()}
