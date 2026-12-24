"""How many units of each product are on the shelf. One unit is one piece."""

ON_HAND: dict[str, int] = {}


class OutOfStock(Exception):
    """There are fewer units than asked for."""


def on_hand(sku: str) -> int:
    return ON_HAND.get(sku, 0)


def add(sku: str, units: int) -> int:
    """Put units on the shelf; a negative number takes them off. Returns the new level."""
    if on_hand(sku) + units < 0:
        raise OutOfStock(sku)
    ON_HAND[sku] = on_hand(sku) + units
    return ON_HAND[sku]
