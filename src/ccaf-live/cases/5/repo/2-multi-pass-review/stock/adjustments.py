"""Corrections after somebody has counted the shelf."""

from stock import audit, levels


def correct(sku: str, counted: int, person: str) -> int:
    """Set the level to what was counted. Returns the new level."""
    difference = levels.on_hand(sku) - counted
    if difference:
        levels.add(sku, difference)
        audit.record(person, sku, difference, "count")
    return levels.on_hand(sku)
