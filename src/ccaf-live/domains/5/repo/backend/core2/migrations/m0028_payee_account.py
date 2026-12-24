"""Every order gets the account of its payee. Until now there was only a name, and the clerks looked it up."""

RAN_ON = "2025-10-14"
FOUND_BY_HAND: dict[str, str] = {}  # name -> account, filled by the payments team before the run


def up(orders: dict) -> None:
    for number, order in orders.items():
        if "payee_account" not in order:
            order["payee_account"] = FOUND_BY_HAND.get(order["payee"], f"ASK-{number}")
