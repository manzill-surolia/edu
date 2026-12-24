"""Which checks a new order goes through. Each one returns why the order is refused, or ''."""

from core2.orders.double import find_double
from core2.orders.limits import over_limit, wrong_day

CHECKS = {
    "app": (wrong_day, over_limit, find_double),
    "branch": (wrong_day, find_double),  # the clerk has looked at the limit already
    "phone": (wrong_day, over_limit, find_double),
}


def names(desk: str) -> list[str]:
    """For the yearly report to the auditors."""
    return [check.__name__ for check in CHECKS[desk]]
