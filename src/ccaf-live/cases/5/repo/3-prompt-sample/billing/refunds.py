"""Give back a part of an invoice."""

from decimal import Decimal

from billing.records import Invoice


def refund(invoice: Invoice, share: str) -> Decimal:
    """The amount that goes back. A share of "0.5" is half of the invoice."""
    return invoice.amount * Decimal(share)
