"""Cart totals, in whole cents."""

from shop.discounts import discount_percent


def subtotal(items: list[dict]) -> int:
    return sum(item["price_cents"] * item["qty"] for item in items)


def total(items: list[dict], code: str | None = None) -> int:
    """What the customer pays, in cents, after an optional discount code."""
    amount = subtotal(items)
    if code:
        amount = round(amount * (100 - discount_percent(code)) / 100)
    return amount
