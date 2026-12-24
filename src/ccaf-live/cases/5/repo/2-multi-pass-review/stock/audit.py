"""Who changed the stock, and why."""

LOG: list[dict] = []


def record(person: str, sku: str, units: int, reason: str) -> None:
    LOG.append({"person": person, "sku": sku, "units": units, "reason": reason})


def history(sku: str) -> list[dict]:
    """Every change of one product, oldest first."""
    return [entry for entry in LOG if entry["sku"] == sku]
