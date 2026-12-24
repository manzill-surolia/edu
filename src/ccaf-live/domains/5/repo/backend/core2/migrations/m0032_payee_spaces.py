"""No more spaces at the start and the end of a payee's name. The letters looked untidy."""

RAN_ON = "2026-03-13"


def up(orders: dict) -> None:
    for order in orders.values():
        order["payee"] = " ".join(order["payee"].split())
