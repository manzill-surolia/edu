"""Closed claims. We have to keep them for ten years."""

KEEP_YEARS = 10
CLOSED = []


def close(claim, year):
    # The letters are not kept. amount_lines() can make their figures again from the claim.
    CLOSED.append({"claim": dict(claim), "until": year + KEEP_YEARS})


def throw_away(year):
    """Take out the claims whose ten years are over."""
    CLOSED[:] = [entry for entry in CLOSED if entry["until"] >= year]
