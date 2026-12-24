"""New column match_key, for the check in orders/double.py. It has to be filled and different for every order."""

RAN_ON = "2026-03-12"


def up(orders: dict) -> None:
    """Orders that are here already get their own number as key for now, so the run takes seconds and not hours.
    The real keys follow."""
    for number, order in orders.items():
        order["match_key"] = f"OLD-{number}"
