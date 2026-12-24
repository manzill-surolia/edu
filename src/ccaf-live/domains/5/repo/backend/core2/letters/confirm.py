"""The letter that confirms a new standing order."""

OUTBOX: list[str] = []


def send(number: str, order: dict) -> None:
    """One letter for one order. It goes out with the evening post."""
    OUTBOX.append(f"{number}: from now on we pay ${order['amount'] / 100:,.2f} to {order['payee']} on day {order['day']} of every "
                  f"month. If this is not what you want, call us within 14 days.")
