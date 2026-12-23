"""
The support team's backend: customers, orders and refunds, held in memory.

The agent never sees this data directly. It can only reach it through the four tools of the scenario:
get_customer, lookup_order, process_refund and escalate_to_human.
"""

from __future__ import annotations

import copy

CUSTOMERS = {
    "C-501": {"customer_id": "C-501", "name": "Asha Verma", "email": "asha@example.com", "tier": "gold"},
    "C-502": {"customer_id": "C-502", "name": "Rohan Mehta", "email": "rohan@example.com", "tier": "standard"},
    "C-503": {"customer_id": "C-503", "name": "Rohan Mehta", "email": "r.mehta@example.com", "tier": "standard"},
}

_ORDERS = {
    "A-1001": {"order_id": "A-1001", "customer_id": "C-501", "item": "Desk lamp", "total": 47.50, "status": "delivered", "delivered": "2026-12-02"},
    "A-1002": {"order_id": "A-1002", "customer_id": "C-501", "item": "Office chair", "total": 780.00, "status": "delivered", "delivered": "2026-12-05"},
    "A-1003": {"order_id": "A-1003", "customer_id": "C-502", "item": "Monitor stand", "total": 62.00, "status": "in transit", "delivered": None},
    "A-1004": {"order_id": "A-1004", "customer_id": "C-501", "item": "USB hub", "total": 25.00, "status": "delivered", "delivered": "2026-12-08"},
}
ORDERS = copy.deepcopy(_ORDERS)
REFUNDS: list[dict] = []
ESCALATIONS: list[dict] = []


def reset() -> None:
    """Back to the starting data, so one page can run several cases."""
    ORDERS.clear()
    ORDERS.update(copy.deepcopy(_ORDERS))
    REFUNDS.clear()
    ESCALATIONS.clear()


def get_customer(email: str) -> dict:
    for c in CUSTOMERS.values():
        if c["email"] == email:
            return dict(c)
    raise LookupError(f"no customer with email {email}")


def lookup_order(order_id: str) -> dict:
    if order_id not in ORDERS:
        raise LookupError(f"no order {order_id}")
    return dict(ORDERS[order_id])


def process_refund(customer_id: str, order_id: str, amount: float) -> dict:
    order = lookup_order(order_id)
    if order["customer_id"] != customer_id:
        raise PermissionError(f"order {order_id} does not belong to {customer_id}")
    if amount > order["total"]:
        raise ValueError(f"refund {amount:.2f} is more than the order total {order['total']:.2f}")
    refund = {"refund_id": f"R-{len(REFUNDS) + 1:03d}", "order_id": order_id, "amount": amount, "status": "approved"}
    REFUNDS.append(refund)
    return refund


def escalate_to_human(customer_id: str, reason: str, summary: str) -> dict:
    ticket = {"ticket_id": f"H-{len(ESCALATIONS) + 1:03d}", "customer_id": customer_id, "reason": reason, "summary": summary}
    ESCALATIONS.append(ticket)
    return ticket


TOOL_FUNCS = {"get_customer": get_customer, "lookup_order": lookup_order,
              "process_refund": process_refund, "escalate_to_human": escalate_to_human}


def _tool(name: str, description: str, **props: dict) -> dict:
    return {"name": name, "description": description, "strict": True,
            "input_schema": {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}}


# What Claude sees. The description says when to use each tool; page S1.2 is about writing these well.
TOOLS = [
    _tool("get_customer", "Find and verify a customer by email address. Call this before any order or refund tool.",
          email={"type": "string"}),
    _tool("lookup_order", "Get one order by its id (format A-1234): item, total, status, delivery date.",
          order_id={"type": "string"}),
    _tool("process_refund", "Refund an order to the verified customer who placed it. amount is in dollars.",
          customer_id={"type": "string"}, order_id={"type": "string"}, amount={"type": "number"}),
    _tool("escalate_to_human", "Hand the case to a human agent when policy doesn't cover it or the customer asks for a person.",
          customer_id={"type": "string"}, reason={"type": "string"}, summary={"type": "string"}),
]
