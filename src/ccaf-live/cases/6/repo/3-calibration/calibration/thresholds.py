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


def threshold(claims: list[Labelled]) -> float | None:
    # Step 5: Calibrate review thresholds using labeled validation sets: the lowest confidence where 98% were right.
    #
    #   With the old prompt, vehicle claims stated at 0.96 or more were right only 12 times in 16, less often than those at 0.90 to 0.92, 12 in 15: a higher confidence didn't mean right more often, so no threshold could let only right vehicle claims through.
    #
    #   Good practice: set the confidence at which output skips review from labelled examples, per type, and send everything to a person when no threshold reaches your target.
    #   Bad practice: typing in one threshold for every type, as OLD_THRESHOLD (0.90) does: where higher confidence isn't right more often, wrong results go through.
    #
    #   So the threshold is worked out from the labelled claims, never typed in, and None means a person checks them all: threshold(claims) returns it for one claim type.
    # rows pairs each weakest(record, fields) confidence with right or wrong; complete(claim) leaves out claims with a null, which a person sees anyway.
    rows = [(weakest(claim.record, claim.truth)[0], not wrong_fields(claim)) for claim in claims if complete(claim)]
    for limit in sorted({sure for sure, _ in rows}):
        # From the lowest confidence up: the first limit with at least MIN_CLAIMS (20) claims at or above it, and TARGET (98%) of them right.
        above = [right for sure, right in rows if sure >= limit]
        if len(above) >= MIN_CLAIMS and sum(above) / len(above) >= TARGET:
            return limit
    # No limit works, with too few claims or sure ones wrong too, so no claim of this type goes on alone.
    return None


def thresholds(labelled: dict[str, list[Labelled]]) -> dict[str, float | None]:
    return {kind: threshold(claims) for kind, claims in labelled.items()}
