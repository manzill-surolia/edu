"""The daily report."""

from billing.records import Order


def orders_of_day(orders: list[Order], day: str) -> list[Order]:
    """The orders of one day, written "2025-01-15"."""
    return [order for order in orders if order.created_at.date().isoformat() == day]
