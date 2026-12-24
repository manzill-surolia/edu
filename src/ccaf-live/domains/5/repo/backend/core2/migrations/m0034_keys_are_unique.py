"""A test of the data after 0033: every order has a match_key, and no two are the same."""

RAN_ON = "2026-03-17"


def up(orders: dict) -> None:
    """It changes nothing. It stops the release when something is wrong."""
    keys = [order["match_key"] for order in orders.values()]
    if "" in keys or len(set(keys)) != len(keys):
        raise ValueError("match_key is empty or not unique, look at 0031 and 0033")
