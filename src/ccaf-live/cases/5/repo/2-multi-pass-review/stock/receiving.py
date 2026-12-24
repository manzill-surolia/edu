"""Deliveries that arrive at the warehouse."""

from stock import audit, levels, suppliers


def receive(supplier: str, message: dict, signature: str | None, person: str) -> int:
    """Put a delivery on the shelf. A line without a quantity is one unit. Returns the units that came in."""
    total = 0
    for line in suppliers.delivery(supplier, message, signature):
        quantity = int(line.get("quantity") or 1)
        levels.add(line["sku"], quantity)
        audit.record(person, line["sku"], quantity, "delivery")
        total += quantity
    return total
