"""Stopped orders get the day on which they were stopped. Before, they were deleted, and nobody could look them up."""

RAN_ON = "2026-03-20"


def up(orders: dict) -> None:
    for order in orders.values():
        order.setdefault("stopped_on", None)
