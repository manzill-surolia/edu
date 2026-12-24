"""Simple limits for a new order."""

MOST = 500_000  # cents a month, for one order
LAST_DAY = 28  # every month has this day


def over_limit(order: dict, orders: dict) -> str:
    """Too much money for an order without a signature."""
    if order["amount"] > MOST:
        return f"more than ${MOST / 100:,.2f} needs a signature in a branch"
    return ""


def wrong_day(order: dict, orders: dict) -> str:
    """A day that some months don't have."""
    if not 1 <= order["day"] <= LAST_DAY:
        return f"day {order['day']} is not possible, choose 1 to {LAST_DAY}"
    return ""
