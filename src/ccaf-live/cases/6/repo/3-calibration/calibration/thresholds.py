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

# threshold(): works out the confidence from which a claim of one type may go on without a person, or None when there is none.
#   def threshold(...)      makes a function with this name; thresholds()
#                           runs it once for each claim type
#   claims: list[Labelled]  input: one type's labelled claims: the 50
#                           vehicle claims
#   -> float | None         returns the lowest confidence that is safe:
#                           0.92 for medical; None for vehicle
def threshold(claims: list[Labelled]) -> float | None:
    # Step 5:

    # We start an empty list of pairs: the confidence of a claim's weakest field, and whether the claim is right.
    rows = []

    # We go through the labelled claims one at a time.
    for claim in claims:
        # A claim with a null goes to a person anyway, so it says nothing about a threshold: if complete() says so, we skip it.
        if not complete(claim):
            continue

        # weakest() gives (confidence, field) of the field the model was least sure of; we keep the confidence, [0]: 0.91.
        weakest_confidence = weakest(claim.record, claim.truth)[0]

        # The claim is right when wrong_fields() finds no wrong field (not makes an empty list True).
        all_right = not wrong_fields(claim)

        # We add the pair to rows: (0.91, False).
        rows.append((weakest_confidence, all_right))

    # We try each confidence that occurs as a limit, from the lowest up.
    #   {sure for sure, _ in rows}  each confidence once (a set; the braces
    #                               are a short for loop; _ is the part
    #                               we don't need)
    #   sorted(...)                 a list of them, lowest first
    for limit in sorted({sure for sure, _ in rows}):
        # We start an empty list: for the claims at or above the limit, whether each is right.
        above = []

        # We go through the pairs in rows.
        for sure, right in rows:
            # If the claim's confidence is at or above the limit, we keep whether it is right.
            if sure >= limit:
                above.append(right)

        # The first limit with at least MIN_CLAIMS (20) claims at or above it, and TARGET (98%) of them right, is returned.
        #   len(above) >= MIN_CLAIMS  enough claims to tell: 20 or more
        #   sum(above)                counts the True values: the right ones
        #   / len(above) >= TARGET    their share is 0.98 or more
        if len(above) >= MIN_CLAIMS and sum(above) / len(above) >= TARGET:
            return limit

    # No limit works, with too few claims or sure ones wrong too, so we return None: no claim of this type goes on alone.
    return None



def thresholds(labelled: dict[str, list[Labelled]]) -> dict[str, float | None]:
    return {kind: threshold(claims) for kind, claims in labelled.items()}
