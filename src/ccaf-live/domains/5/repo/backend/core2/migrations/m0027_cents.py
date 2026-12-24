"""Amounts become whole cents. 0.1 + 0.2 is not 0.3 in a computer, and the ledger noticed."""

RAN_ON = "2025-09-02"


def up(orders: dict) -> None:
    for order in orders.values():
        if isinstance(order["amount"], float):
            order["amount"] = round(order["amount"] * 100)
