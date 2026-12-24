"""
Which claims people check: a fixed number from every claim type.

Not one sample over the whole month.
  - A small type would get too few checked claims for a number.
"""

from __future__ import annotations

from collections import Counter

SIZES = {"medical": 50, "property": 25, "vehicle": 50}  # the case study's sample
OTHER = 25  # for a type that isn't listed above, so that a new one is never left out


def every_nth(ids: list, size: int) -> list:
    """`size` entries, spread evenly over the list, so that this program prints the same every time. In real use pick at
    random (random.sample): in an evenly spaced sample a pattern in the list, such as one per weekday, can hide errors."""
    size = min(size, len(ids))
    return [ids[i * len(ids) // size] for i in range(size)]


def stratified(month: dict[str, list[str]], sizes: dict[str, int] = SIZES) -> dict[str, list[str]]:
    # Step 2: Sample the claims type by type (stratified random sampling).
    #   Why: a small type then gets enough checked claims for its own number.
    #   - However few claims it has in the month.
    return {kind: every_nth(ids, sizes.get(kind, OTHER)) for kind, ids in month.items()}


def one_sample(month: dict[str, list[str]], size: int) -> Counter:
    """For comparison: the same number of claims from the whole month. {claim type: how many it gets}"""
    return Counter(every_nth([kind for kind, ids in month.items() for _ in ids], size))
