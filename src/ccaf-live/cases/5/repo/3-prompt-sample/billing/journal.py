"""The bookkeeping."""

from billing.records import Invoice


def book(invoice: Invoice) -> dict:
    """The line for the journal."""
    kind = "sale"
    return {"invoice": invoice.id, "type": kind, "amount": invoice.amount}
