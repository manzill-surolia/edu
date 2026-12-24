"""Orders for day 29, 30 and 31 pay on day 28, so that February needs no rule of its own."""

RAN_ON = "2025-11-20"


def up(orders: dict) -> None:
    for order in orders.values():
        order["day"] = min(order["day"], 28)
