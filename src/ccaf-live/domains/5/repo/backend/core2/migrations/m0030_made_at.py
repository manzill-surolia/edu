"""Every order says at which desk it was made. For old ones that is a guess from the clerk's number."""

RAN_ON = "2026-01-15"


def up(orders: dict) -> None:
    for order in orders.values():
        clerk = order.pop("clerk", "")
        order.setdefault("made_at", "app" if not clerk else "phone" if clerk.startswith("P") else "branch")
