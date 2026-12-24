"""
The support team's backend: customers, orders, refunds and hand-overs, held in memory.

The agent never sees this data directly. It can only reach it through the four MCP tools in mcp_server/.
A real project would call its order system and its ticket system here.
"""

from __future__ import annotations

import copy
from datetime import date, timedelta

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
# What a real order system sends along with every order, although a support case never needs it.
_WAREHOUSE = {
    "warehouse": "WH-07", "pick_batch": "PB-88121", "carrier": "QuickShip", "carrier_service": "2-day",
    "tracking_events": [{"code": c, "hub": "Hub 14", "scanner": "S-220"} for c in ("PU", "AR", "DP", "OD", "DL")],
    "box": {"length_cm": 40, "width_cm": 30, "height_cm": 22, "weight_g": 1840}, "tax_code": "TX-2",
    "payment": {"method": "card", "network": "visa", "auth_code": "8841", "settled": True},
    "marketing": {"campaign": "WINTER", "segment": "S3", "coupon": None}, "gift_wrap": False,
    "invoice_url": "https://shop.example.com/invoices/8841", "last_sync": "2026-12-14T03:10:00Z",
}

ORDERS = copy.deepcopy(_ORDERS)
REFUNDS: list[dict] = []
ESCALATIONS: list[dict] = []
OUTAGES: list[str] = []  # put "get_customer" or "lookup_order" here and its next call times out, to try out the error path
TODAY = "2026-12-15"  # the demo's fixed date, so every run is the same; a real system uses the current date
REFUND_DAYS = 30  # policies/refund_policy.md says the same in words


def reset() -> None:
    """Back to the starting data, so one run can go through several cases."""
    ORDERS.clear()
    ORDERS.update(copy.deepcopy(_ORDERS))
    for log in (REFUNDS, ESCALATIONS, OUTAGES):
        log.clear()


def _reach(name: str) -> None:
    if name in OUTAGES:
        OUTAGES.remove(name)
        raise TimeoutError(f"{name} did not answer")


def find_by_email(email: str) -> list[dict]:
    _reach("get_customer")
    return [dict(c) for c in CUSTOMERS.values() if c["email"] == email.strip().lower()]


def find_by_name(name: str) -> list[dict]:
    _reach("get_customer")
    return [dict(c) for c in CUSTOMERS.values() if c["name"].lower() == name.strip().lower()]


def lookup_order(order_id: str) -> dict:
    _reach("lookup_order")
    if order_id not in ORDERS:
        raise LookupError(f"no order {order_id}")
    return ORDERS[order_id] | _WAREHOUSE


def refunded(order_id: str) -> float:
    """Dollars already paid back for this order."""
    return sum(r["amount"] for r in REFUNDS if r["order_id"] == order_id)


# The backend's refund system: it pays back an order after checking owner, delivery, 30 days, total.
# Reached as the process_refund MCP tool (HANDLERS in mcp_server/server.py), never by Claude directly.
def process_refund(customer_id: str, order_id: str, amount: float) -> dict:
    """All refunds of an order together can't exceed its total. That also makes a repeated full refund
    harmless, for example after a timeout. The policy's 30 days are checked here too, in code, because this
    rule moves money and a prompt would only make it likely."""
    order, paid = lookup_order(order_id), refunded(order_id)
    if order["customer_id"] != customer_id:
        raise PermissionError(f"order {order_id} does not belong to {customer_id}")
    if order["status"] != "delivered":
        raise ValueError(f"order {order_id} is not delivered yet")
    if date.fromisoformat(TODAY) - date.fromisoformat(order["delivered"]) > timedelta(days=REFUND_DAYS):
        raise ValueError(f"order {order_id} was delivered on {order['delivered']}, more than {REFUND_DAYS} days ago")
    if paid and paid + amount > order["total"]:
        raise ValueError(f"${paid:.2f} of order {order_id} is already refunded")
    if amount > order["total"]:
        raise ValueError(f"refund {amount:.2f} is more than the order total {order['total']:.2f}")
    # The refund system answers in its own format: status 1 is pending, 2 is approved, and created is a Unix time.
    refund = {"refund_id": f"R-{len(REFUNDS) + 1:03d}", "order_id": order_id, "amount": amount, "status": 2, "created": 1797292800}
    REFUNDS.append(refund)
    return dict(refund)


def open_ticket(customer_id: str | None, reason: str, summary: object) -> dict:
    ticket = {"ticket_id": f"H-{len(ESCALATIONS) + 1:03d}", "customer_id": customer_id, "reason": reason, "summary": summary}
    ESCALATIONS.append(ticket)
    return dict(ticket)
