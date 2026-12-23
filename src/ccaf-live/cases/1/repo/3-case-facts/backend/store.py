"""
The shop's pretend systems: customers, orders, card charges, refunds and the tickets people work on, held in memory.

Three things here can get lost in a long conversation: John's card was charged $47.50 too much, his order changes
while the case is open (work_tickets() is a person at the shipping desk), and one issue is solved by the agent, the
other by a person. OUTAGES makes a system fail once, to see what an error does to the case.
"""

from __future__ import annotations

import copy
from datetime import date

TODAY = date(2026, 6, 15)  # fixed, so every run and every test sees the same case
CUSTOMERS = {
    "C-12345": {"customer_id": "C-12345", "name": "John Miller", "email": "john@example.com"},
    "C-12346": {"customer_id": "C-12346", "name": "Mei Tanaka", "email": "mei@example.com"},
}
_ORDERS = {
    "O-12345": {"order_id": "O-12345", "customer_id": "C-12345", "item": "Desk, oak", "price": 252.00, "tax": 47.50,
                "charged": 347.00, "status": "shipped", "due": "2026-06-10", "tracking_number": None,
                "tracking_added_by": None, "warehouse": "W-7, aisle 12", "carrier_code": "GRD-2", "weight_kg": 31.4},
    "O-12346": {"order_id": "O-12346", "customer_id": "C-12346", "item": "Desk lamp", "price": 40.00, "tax": 7.60,
                "charged": 47.60, "status": "shipped", "due": "2026-06-17", "tracking_number": "TRK-70551",
                "tracking_added_by": "the warehouse system", "warehouse": "W-2, aisle 3", "carrier_code": "GRD-2", "weight_kg": 1.2},
}
TEAMS = {"late_delivery": "the shipping desk", "billing": "the billing team", "other": "customer care"}
ORDERS = copy.deepcopy(_ORDERS)
REFUNDS: list[dict] = []
TICKETS: list[dict] = []
OUTAGES: list[str] = []  # put "billing" in: the next billing check gets no answer


def reset(outage: str = "") -> None:
    """Back to the starting data, so every run and every test begins the same."""
    ORDERS.clear()
    ORDERS.update(copy.deepcopy(_ORDERS))
    REFUNDS.clear()
    TICKETS.clear()
    OUTAGES[:] = [outage] if outage else []


def customer(email: str) -> dict:
    for c in CUSTOMERS.values():
        if c["email"] == email.strip().lower():
            return dict(c)
    raise LookupError(f"No customer has the email {email}.")


def _order(customer_id: str, order_id: str) -> dict:
    found = ORDERS.get(order_id)
    if found is None or found["customer_id"] != customer_id:
        raise LookupError(f"{customer_id} has no order {order_id}.")
    return found


def order(customer_id: str, order_id: str) -> dict:
    """The order as the order system has it now. The card charge is in the billing system, not here."""
    found = _order(customer_id, order_id)
    shown = {k: v for k, v in found.items() if k not in ("customer_id", "price", "tax", "charged")}
    late = (TODAY - date.fromisoformat(found["due"])).days
    return shown | {"total": found["price"] + found["tax"], "days_late": max(late, 0)}


def billing(customer_id: str, order_id: str) -> dict:
    """What the card was charged against the order's total. An overcharge of 0 is an answer; an outage is not."""
    found = _order(customer_id, order_id)
    if "billing" in OUTAGES:
        OUTAGES.remove("billing")
        raise TimeoutError("The billing system did not answer. Nothing was checked. Try the same call again.")
    over = round(found["charged"] - found["price"] - found["tax"], 2)
    reason = None if over == 0 else "tax was added twice" if over == found["tax"] else "the charge is above the total"
    return {"order_id": order_id, "charged": found["charged"], "overcharge": over, "reason": reason}


def pay_refund(customer_id: str, order_id: str, amount: float) -> dict:
    """Pay back an overcharge, or the part of it that is still open. Never more."""
    found = _order(customer_id, order_id)
    paid = sum(r["amount"] for r in REFUNDS if r["order_id"] == order_id)
    still_open = round(found["charged"] - found["price"] - found["tax"] - paid, 2)
    if not 0 < amount <= still_open:
        raise ValueError(f"No refund was paid. {order_id} has ${max(still_open, 0):.2f} of overcharge left to refund.")
    REFUNDS.append({"refund_id": f"R-{len(REFUNDS) + 1:03d}", "order_id": order_id, "amount": amount, "status": "approved"})
    return dict(REFUNDS[-1])


def open_ticket(customer_id: str, order_id: str, issue: str) -> dict:
    """Hand one issue to the team of people that works on it."""
    _order(customer_id, order_id)
    if issue not in TEAMS:
        raise ValueError(f"No ticket was opened. issue must be one of: {', '.join(TEAMS)}.")
    TICKETS.append({"ticket_id": f"H-{len(TICKETS) + 1:03d}", "order_id": order_id, "issue": issue, "team": TEAMS[issue], "status": "open"})
    return dict(TICKETS[-1])


def work_tickets() -> list[str]:
    """What people do between two messages of the customer: the shipping desk finds a late parcel and adds its tracking
    number. Returns the tickets they closed."""
    closed = [t for t in TICKETS if t["issue"] == "late_delivery" and t["status"] == "open"]
    for t in closed:
        ORDERS[t["order_id"]].update(status="in transit", due="2026-06-18", tracking_number="TRK-88213",
                                     tracking_added_by="a person at the shipping desk")
        t["status"] = "done"
    return [t["ticket_id"] for t in closed]
