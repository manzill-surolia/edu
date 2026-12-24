"""Standing orders that a customer gives on the phone. The clerk reads the form back before it is saved."""

from core2.orders import intake

FORM = ("account", "payee", "payee_account", "amount", "day")


class FormError(Exception):
    """Something is missing, so the clerk has to ask again."""


def read_back(form: dict) -> str:
    """What the clerk says before the customer agrees."""
    return f"${form['amount'] / 100:,.2f} to {form['payee']}, on day {form['day']} of every month. Is that right?"


def take_order(form: dict, made_on: str, agreed: bool) -> str:
    """One call. Returns the number of the new order."""
    missing = [field for field in FORM if not form.get(field)]
    if missing:
        raise FormError(f"ask again for: {', '.join(missing)}")
    if not agreed:
        raise FormError("the customer has not agreed")
    order = {field: form[field] for field in FORM}
    return intake.accept(order, desk="phone", made_on=made_on)
