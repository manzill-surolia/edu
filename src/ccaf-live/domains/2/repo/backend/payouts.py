"""
The money side of the insurer: accounts, this week's payouts, tickets for a person, and a pretend bank.

The bank knows every transfer by a key. A second request with the same key books nothing new, it gets the first booking
back. That is what makes it safe to ask again when an answer got lost. Real payment services work this way too.
"""

from __future__ import annotations

from backend import outages

TODAY = "2026-12-09"  # the pretend day of every run
ACCOUNTS = {"C-41": "active", "C-42": "locked", "C-43": "active"}  # locked: nothing may be shown or paid until it is checked

PAYOUTS: list[dict] = []  # this week's payouts that the bank has confirmed
OPEN: dict[str, dict] = {}  # claim -> a payout that was sent, and the bank has not confirmed it yet
TICKETS: list[dict] = []  # what a person has to take over
BOOKED: dict[str, dict] = {}  # inside the bank: key -> transfer. Only transfer() looks here, and the tests


def reset() -> None:
    for records in (PAYOUTS, OPEN, TICKETS, BOOKED):
        records.clear()


def paid_for(claim_id: str) -> list[dict]:
    return [p for p in PAYOUTS if p["claim_id"] == claim_id]


def this_week(customer_id: str, besides: str) -> float:
    """What the customer got this week. A payout without the bank's answer counts too, because the money may be out;
    only the one for the claim `besides` doesn't: that is the payout which is being tried again."""
    waiting = [p for claim_id, p in OPEN.items() if claim_id != besides]
    return round(sum(p["amount"] for p in [*PAYOUTS, *waiting] if p["customer_id"] == customer_id), 2)


def transfer(key: str, customer_id: str, amount: float) -> dict:
    """The bank. After "no answer" nobody knows if the money went out; here it did."""
    trouble = outages.next_for("bank")
    if trouble == "503":
        raise ConnectionError("503 Service Unavailable")
    booked = BOOKED.setdefault(key, {"transfer_id": f"B-{len(BOOKED) + 1}", "customer_id": customer_id, "amount": amount})
    if trouble == "no answer":
        raise TimeoutError("no answer within 5 seconds")
    return dict(booked)


def confirm(claim_id: str, booked: dict) -> None:
    OPEN.pop(claim_id, None)
    PAYOUTS.append({"claim_id": claim_id, **booked})


def open_ticket(**fields) -> dict:
    TICKETS.append({"ticket_id": f"T-{len(TICKETS) + 1}", **fields})
    return dict(TICKETS[-1])
