"""
Last month's automated claims, by type. All invented.

The case study doesn't say how many claims of each type there are. These numbers were picked so that the average over all
types is the 96% it reports. Only the ids matter here: people check a sample, and what they found is in labelled.jsonl.
"""

from __future__ import annotations

MONTH = {"medical": ("MED", 4400), "property": ("PRO", 250), "vehicle": ("VEH", 350)}


def automated() -> dict[str, list[str]]:
    """{claim type: the ids of last month's claims that no person looked at}"""
    return {kind: [f"{prefix}-{number:04}" for number in range(1, count + 1)] for kind, (prefix, count) in MONTH.items()}
