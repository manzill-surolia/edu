"""
What each plan costs a day, worked out from the number of claims.

The given numbers: 50,000 claims, $500 a day and "50% cheaper".
  - They don't say how many claims are same-day.
  - SAME_DAY is our assumption: change it and run the program again.
"""

from __future__ import annotations

CLAIMS_A_DAY = 50_000
COST_A_DAY = 500.00  # when every claim goes through the Messages API
BATCH_PRICE = 0.5  # of the normal price, for what goes in and for what comes out
SAME_DAY = 15_000


def cost_a_day(in_batches: int) -> float:
    """Dollars a day when this many of the claims go through the Message Batches API."""
    if not 0 <= in_batches <= CLAIMS_A_DAY:
        raise ValueError(f"in_batches must be from 0 to {CLAIMS_A_DAY}")
    each = COST_A_DAY / CLAIMS_A_DAY
    return each * (CLAIMS_A_DAY - in_batches) + each * BATCH_PRICE * in_batches


#   Good practice: price each plan beside its waiting time before you choose, because the Message Batches API halves the cost, but a batch can take up to 24 hours to finish.

#   Bad practice: choosing the cheapest plan on price alone: all in batches saves the most on paper, and the cost moves to reviewers who wait a day for their claims.

def plans(same_day: int = SAME_DAY) -> list[tuple[str, float, str]]:
    """(plan, dollars a day, when a reviewer has a same-day claim)."""
    # Step 2:

    return [("all now", cost_a_day(0), "in seconds"),
            ("all in batches", cost_a_day(CLAIMS_A_DAY), "within 24 hours"),
            # Only the backlog, CLAIMS_A_DAY - same_day claims, gets the discount; the same-day claims still come back in seconds.
            ("backlog in batches", cost_a_day(CLAIMS_A_DAY - same_day), "in seconds")]
