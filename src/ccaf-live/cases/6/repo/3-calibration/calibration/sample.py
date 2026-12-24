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
    # Step 2: Use stratified random sampling for measuring error rates in high-confidence extractions, type by type.
    #
    #   One sample of 125 claims from the whole month would hold about 110 medical claims and only 8 vehicle claims, too few to say how often vehicle claims are right; 50 medical, 25 property and 50 vehicle claims give each type a number of its own.
    #
    #   Good practice: check a set number of Claude's outputs from every type, picked at random, so even a small type has enough checked items to give its own error rate.
    #   Bad practice: checking one random sample of all the output: a type with few items gets only a handful checked, too few to tell how often it is wrong.
    #
    #   So each claim type gets its own share of the checked claims, however few it has in the month: stratified(month, sizes) picks them with every_nth(ids, size).
    # sizes.get(kind, OTHER) gives each type its share: SIZES from the case study, and OTHER (25) for a type not listed, so a new one is never left out.
    # every_nth(ids, size) spreads the picks evenly, so the run prints the same every time; in real use random.sample picks them.
    return {kind: every_nth(ids, sizes.get(kind, OTHER)) for kind, ids in month.items()}


def one_sample(month: dict[str, list[str]], size: int) -> Counter:
    """For comparison: the same number of claims from the whole month. {claim type: how many it gets}"""
    return Counter(every_nth([kind for kind, ids in month.items() for _ in ids], size))
