"""Is a request for a refund right? A handler asks this before any money goes back."""

from datetime import date
from decimal import Decimal


def refund_problem(request: dict, today: date) -> str | None:
    """None: the refund can go out. Otherwise one fixed word for what is wrong: the `kind` of the ErrorReply."""
    if not request["customer_id"].startswith("C-"):
        return "no_customer"

    try:
        paid_on = date.fromisoformat(request["paid_on"])
    except ValueError:
        return "bad_date"
    if paid_on > today:
        return "bad_date"

    if Decimal(request["amount"]) != Decimal(request["net"]):
        return "wrong_amount"
    return None
