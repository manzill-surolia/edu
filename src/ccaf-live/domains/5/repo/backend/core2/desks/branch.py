"""Standing orders on paper. The customer signs in the branch, and a clerk types the form in."""

from core2.orders import intake

FIELDS = ("account", "payee", "payee_account", "amount", "day")


class NotSigned(Exception):
    """Without a signature the paper is worth nothing."""


def cents(written: str) -> int:
    """"1,450.00" on paper becomes 145000."""
    whole, _, rest = written.replace("$", "").replace(",", "").strip().partition(".")
    return int(whole) * 100 + int((rest + "00")[:2])


def type_in(paper: dict, made_on: str) -> str:
    """One form. Returns the number of the new order."""
    if not paper.get("signed"):
        raise NotSigned(paper.get("account", "no account"))
    order = {field: paper[field] for field in FIELDS}
    order["amount"] = cents(paper["amount"])
    return intake.accept(order, desk="branch", made_on=made_on)
