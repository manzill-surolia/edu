"""The one way in for a new standing order. Every desk uses it."""

from core2.letters import confirm
from core2.orders import checks, store
from core2.orders.match_key import make_key


class Refused(Exception):
    """A check said no. The text goes back to the desk."""


def accept(order: dict, desk: str, made_on: str) -> str:
    """Check a new order, save it and confirm it. Returns its number."""
    order = {**order, "made_at": desk, "made_on": made_on}
    order["match_key"] = make_key(order)
    for check in checks.CHECKS[desk]:
        why = check(order, store.ORDERS)
        if why:
            raise Refused(why)
    number = store.save(order)
    confirm.send(number, order)
    return number
