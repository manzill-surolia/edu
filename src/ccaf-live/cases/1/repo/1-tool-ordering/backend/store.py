"""
The shop's pretend systems: customers, orders and the refunds paid, held in memory.

Two customers are called John Smith. That is the whole problem of this case study: a name doesn't say who is
writing, an email match does. Like the old system it stands for, pay_refund() pays whoever the call names. It
checks the amount, not the person: who may ask is the hook's job (hooks/verify_first.py).
"""

from __future__ import annotations

import copy

CUSTOMERS = {
    "C-101": {"customer_id": "C-101", "name": "John Smith", "email": "john.smith@example.com"},
    "C-102": {"customer_id": "C-102", "name": "John Smith", "email": "jsmith.home@example.com"},
    "C-103": {"customer_id": "C-103", "name": "Mei Tanaka", "email": "mei@example.com"},
}
_ORDERS = {
    "A-2001": {"order_id": "A-2001", "customer_id": "C-101", "item": "Headphones", "total": 129.00, "status": "delivered"},
    "A-2002": {"order_id": "A-2002", "customer_id": "C-102", "item": "Blender", "total": 64.00, "status": "delivered"},
    "A-2003": {"order_id": "A-2003", "customer_id": "C-103", "item": "Kettle", "total": 38.50, "status": "in transit"},
}
ORDERS = copy.deepcopy(_ORDERS)
REFUNDS: list[dict] = []


def reset() -> None:
    """Back to the starting data, so every run and every test begins the same."""
    ORDERS.clear()
    ORDERS.update(copy.deepcopy(_ORDERS))
    REFUNDS.clear()


def find_by_email(email: str) -> list[dict]:
    return [dict(c) for c in CUSTOMERS.values() if c["email"] == email.strip().lower()]


def find_by_name(name: str) -> list[dict]:
    return [dict(c) for c in CUSTOMERS.values() if c["name"].lower() == name.strip().lower()]


def order(order_id: str) -> dict:
    if order_id not in ORDERS:
        raise LookupError(f"no order {order_id}")
    return dict(ORDERS[order_id])


def refunded(order_id: str) -> float:
    return sum(r["amount"] for r in REFUNDS if r["order_id"] == order_id)


def pay_refund(customer_id: str, order_id: str, amount: float) -> dict:
    """Pay `amount` to `customer_id` for an order. Refuses more than the order's total, and nothing else."""
    found = order(order_id)
    if customer_id not in CUSTOMERS:
        raise LookupError(f"no customer {customer_id}")
    if amount <= 0 or refunded(order_id) + amount > found["total"]:
        raise ValueError(f"the refund must be above $0 and within the order's total of ${found['total']:.2f}")
    refund = {"refund_id": f"R-{len(REFUNDS) + 1:03d}", "customer_id": customer_id, "order_id": order_id, "amount": amount}
    REFUNDS.append(refund)
    return dict(refund)
