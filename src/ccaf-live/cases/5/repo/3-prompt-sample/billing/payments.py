"""Take a payment."""

from billing.records import Invoice


def pay(invoice: Invoice, amount: str) -> str:
    """Mark the invoice as paid and return the receipt."""
    invoice.status = "paid"
    return f"{invoice.id}: {amount} received"
