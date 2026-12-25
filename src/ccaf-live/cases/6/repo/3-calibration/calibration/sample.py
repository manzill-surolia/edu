"""
Which claims people check: a fixed number from every claim type.

Not one sample over the whole month.
  - A small type would get too few checked claims for a number.
"""

from __future__ import annotations

from collections import Counter

SIZES = {"medical": 50, "property": 25, "vehicle": 50}  # the case study's sample
OTHER = 25  # for a type that isn't listed above, so that a new one is never left out

# A name for the type below.
# The claim ids by claim type: {"vehicle": ["VEH-0001", "VEH-0002", ...]}
ClaimsByType = dict[str, list[str]]


def every_nth(ids: list, size: int) -> list:
    """`size` entries, spread evenly over the list, so that this program prints the same every time. In real use pick at
    random (random.sample): in an evenly spaced sample a pattern in the list, such as one per weekday, can hide errors."""
    size = min(size, len(ids))
    return [ids[i * len(ids) // size] for i in range(size)]


#   Good practice: check a set number of the model's outputs from every type, picked at random, so even a small type has enough checked items to give its own error rate.

#   Bad practice: checking one random sample of all the output: a type with few items gets only a handful checked, too few to tell how often it is wrong.

# stratified(): picks the claims people check, a fixed number from every claim type.
#   def stratified(...)    makes a function with this name; main() in
#                          calibration/report.py runs it
#   month: ClaimsByType    input: last month's automatic claims by type,
#                          {"vehicle": ["VEH-0001", ...], ...}
#   sizes: dict[str, int]  input: how many to check of each type
#   = SIZES                when it is left out: {"vehicle": 50, ...}
#   -> ClaimsByType        returns the ids to check, by type:
#                          {"vehicle": ["VEH-0001", "VEH-0008", ...]}
def stratified(month: ClaimsByType, sizes: dict[str, int] = SIZES) -> ClaimsByType:
    # Step 2:

    # We start an empty dict: claim type -> the ids people check.
    to_check = {}

    # We go through each claim type in month with its list of ids.
    for kind, ids in month.items():
        # We look up how many to check of this type: its number in sizes, or OTHER (25) for a type not listed.
        #   sizes.get(kind, OTHER)  50 for "vehicle"; 25 for a new type
        size = sizes.get(kind, OTHER)

        # every_nth() takes that many ids, spread evenly over the list, and we keep them under the type.
        to_check[kind] = every_nth(ids, size)

    # We return the ids to check, by claim type.
    return to_check



def one_sample(month: dict[str, list[str]], size: int) -> Counter:
    """For comparison: the same number of claims from the whole month. {claim type: how many it gets}"""
    return Counter(every_nth([kind for kind, ids in month.items() for _ in ids], size))
