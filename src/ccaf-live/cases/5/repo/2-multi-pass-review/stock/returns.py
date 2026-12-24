"""Products that customers send back."""

from stock import audit, levels


def take_back(lines: list[dict], person: str) -> int:
    """Put returned products on the shelf. A line without a quantity is one unit. Returns the units that came back."""
    total = 0
    for line in lines:
        quantity = int(line.get("quantity") or 1)
        levels.add(line["sku"], quantity)
        audit.record(person, line["sku"], quantity, "return")
        total += quantity
    return total
