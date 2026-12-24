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
    # Step 5: Find the lowest confidence at which 98% of claims were right.
    #   Why: the threshold must come from labelled claims, not from a guess.
    #   - None: no threshold helps (too few claims, or sure ones wrong too).
    #   - Then a person checks them all.
    rows = [(weakest(claim.record, claim.truth)[0], not wrong_fields(claim)) for claim in claims if complete(claim)]
    for limit in sorted({sure for sure, _ in rows}):
        above = [right for sure, right in rows if sure >= limit]
        if len(above) >= MIN_CLAIMS and sum(above) / len(above) >= TARGET:
            return limit
    return None


def thresholds(labelled: dict[str, list[Labelled]]) -> dict[str, float | None]:
    return {kind: threshold(claims) for kind, claims in labelled.items()}
