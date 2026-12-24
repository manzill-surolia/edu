"""Ready-made users, orders and invoices for tests. When a record gets a new field, only this file changes."""

from datetime import datetime
from decimal import Decimal

from billing.records import Invoice, Order, User


def create_user(password: str = "right-password") -> User:
    return User("ada@example.com", password)


def create_order(created_at: str = "2025-01-15T12:00:00+00:00") -> Order:
    return Order("O-1", Decimal("20.00"), datetime.fromisoformat(created_at))


def create_invoice(amount: str = "100.00") -> Invoice:
    return Invoice("I-1", Decimal(amount))
