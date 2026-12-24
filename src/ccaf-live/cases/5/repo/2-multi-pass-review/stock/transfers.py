"""Units that move to another warehouse."""

from stock import audit, levels, reservations

ON_THE_WAY: list[dict] = []


def send(sku: str, units: int, warehouse: str, person: str) -> dict:
    """Take free units off the shelf and note where they go."""
    if units < 1:
        raise ValueError("send at least one unit")
    if reservations.free(sku) < units:
        raise levels.OutOfStock(sku)
    levels.add(sku, -units)
    audit.record(person, sku, -units, f"to {warehouse}")
    ON_THE_WAY.append({"sku": sku, "units": units, "warehouse": warehouse})
    return ON_THE_WAY[-1]
