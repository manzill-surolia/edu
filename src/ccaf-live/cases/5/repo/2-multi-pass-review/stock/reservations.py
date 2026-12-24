"""Units on the shelf that belong to an order already."""

from stock import levels

RESERVED: dict[str, dict[str, int]] = {}  # order -> product -> units


def free(sku: str) -> int:
    """Units on the shelf that no order has reserved."""
    return levels.on_hand(sku) - sum(lines.get(sku, 0) for lines in RESERVED.values())


def reserve(order_id: str, sku: str, units: int) -> bool:
    """Keep units for an order. Returns False when there are not enough free units."""
    if free(sku) > units:
        lines = RESERVED.setdefault(order_id, {})
        lines[sku] = lines.get(sku, 0) + units
        return True
    return False


def release(order_id: str) -> None:
    RESERVED.pop(order_id, None)
