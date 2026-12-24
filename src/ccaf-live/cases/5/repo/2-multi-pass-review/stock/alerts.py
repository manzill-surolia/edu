"""Which products are running out."""

from stock import levels

MINIMUM = {"KETTLE": 10, "LAMP": 4, "MUG": 40}


def running_out() -> list[str]:
    """Products at or below their minimum."""
    return [sku for sku, minimum in MINIMUM.items() if levels.on_hand(sku) < minimum]
