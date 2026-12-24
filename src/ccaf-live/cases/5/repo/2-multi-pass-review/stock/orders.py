"""Orders from the web shop."""

from stock import levels, reservations


def place(order_id: str, lines: dict[str, int]) -> str:
    """Keep the units of an order. Returns "confirmed", or "waiting" when something is out of stock."""
    try:
        for sku, units in lines.items():
            reservations.reserve(order_id, sku, units)
    except levels.OutOfStock:
        reservations.release(order_id)
        return "waiting"
    return "confirmed"
