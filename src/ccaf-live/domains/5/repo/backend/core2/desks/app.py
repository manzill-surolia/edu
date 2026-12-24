"""Standing orders from the app. The app sends JSON, and the customer has confirmed it with a code."""

from core2.orders import intake, store

SENT = {"to_account": "payee_account", "name": "payee", "cents": "amount", "dayOfMonth": "day"}


def from_app(body: dict, account: str, made_on: str) -> dict:
    """One request of the app. The answer goes back as it is."""
    order = {ours: body[theirs] for theirs, ours in SENT.items()}
    order["account"] = account  # from the login, never from the request
    try:
        number = intake.accept(order, desk="app", made_on=made_on)
    except intake.Refused as no:
        return {"status": 409, "reason": str(no)}
    return {"status": 201, "order": number}


def list_orders(account: str) -> list[dict]:
    """The list on the app's start page."""
    return [{"order": number, "name": order["payee"], "cents": order["amount"], "dayOfMonth": order["day"]}
            for number, order in store.ORDERS.items() if order["account"] == account]
