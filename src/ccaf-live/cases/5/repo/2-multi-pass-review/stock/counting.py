"""A stocktake: all counts of one evening, entered together."""

from stock import adjustments


def enter(counts: dict[str, int], person: str) -> dict[str, int]:
    """Correct every product that was counted. Returns the new levels."""
    if any(counted < 0 for counted in counts.values()):
        raise ValueError("a count can't be below zero")
    return {sku: adjustments.correct(sku, counted, person) for sku, counted in counts.items()}
