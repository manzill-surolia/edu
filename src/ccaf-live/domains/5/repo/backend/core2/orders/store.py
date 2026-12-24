"""The saved orders, by their number."""

ORDERS: dict[str, dict] = {}


def next_number() -> str:
    """Numbers are never used twice, also when an order was stopped."""
    return f"SO-{max((int(number[3:]) for number in ORDERS), default=0) + 1}"


def save(order: dict) -> str:
    """Save a new order. Returns its number."""
    number = next_number()
    ORDERS[number] = {**order, "stopped_on": None}
    return number


def stop(number: str, on: str) -> None:
    """A stopped order stays in the table, but it pays nothing more."""
    ORDERS[number]["stopped_on"] = on


def running() -> dict[str, dict]:
    """The orders that still pay."""
    return {number: order for number, order in ORDERS.items() if order["stopped_on"] is None}
