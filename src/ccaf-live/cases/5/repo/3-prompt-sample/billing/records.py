"""What the billing code works with: a user, an order, an invoice."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass
class User:
    email: str
    password: str
    wrong_tries: int = 0


@dataclass
class Order:
    id: str
    amount: Decimal
    created_at: datetime  # with the time zone of the customer


@dataclass
class Invoice:
    id: str
    amount: Decimal
    status: str = "open"
