"""The real match_key for older orders, part 1: the app. Its data are clean."""

from core2.orders.match_key import make_key

RAN_ON = "2026-03-16"


def up(orders: dict) -> None:
    """Part 2, the orders from the branches and the phone, waits until somebody has looked at the payee accounts."""
    for order in orders.values():
        if order["made_at"] == "app":
            order["match_key"] = make_key(order)
