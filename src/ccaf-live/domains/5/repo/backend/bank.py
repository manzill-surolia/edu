"""
The bank's pretend core system: one account, card payments and disputes, in memory.

Every look-up returns the whole record, as an old core system does: 40 fields for one card payment. What a conversation
needs of it is not decided here. The day is fixed, so every run is the same. reset() starts over.
"""

from __future__ import annotations

from datetime import date, timedelta

FIRST_DAY = "2026-04-20"
DISPUTE_DAYS = 60  # a card payment can be disputed for 60 days
PAPERS_DAYS = {"travel": 21, "electronics": 10}  # days to send in receipts and emails; 14 for everything else


class BankError(Exception):
    """The system says no, with the reason in its message."""


def days_after(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def _payment(payment_id: str, booked_on: str, merchant: str, city: str, category: str, amount: float) -> dict:
    n = int(payment_id.split("-")[1])
    return {
        "payment_id": payment_id, "account_id": "A-3310", "customer_id": "C-2041", "card_last4": "5521",
        "merchant": merchant, "merchant_id": f"M{n * 37:08d}", "merchant_category": category, "merchant_city": city,
        "merchant_country": "US", "terminal_id": f"TRM{n * 13:07d}", "acquirer": "Northline Acquiring",
        "amount": amount, "currency": "USD", "original_amount": amount, "original_currency": "USD", "exchange_rate": 1.0,
        "foreign_fee": 0.0, "booked_on": booked_on, "authorised_on": days_after(booked_on, -1),
        "authorised_at": f"{n % 12 + 8:02d}:{n % 60:02d}:07", "settled_on": days_after(booked_on, 1),
        "authorisation_code": f"{n * 91 % 1_000_000:06d}", "trace_number": f"{n * 7919:010d}", "batch": f"B{n % 97:03d}",
        "network": "Meridian", "entry_mode": "online" if category in PAPERS_DAYS else "chip", "wallet": None,
        "pin_checked": False, "contactless": False, "recurring": category == "fitness", "status": "booked",
        "refundable": True, "dispute_until": days_after(booked_on, DISPUTE_DAYS), "points": int(amount),
        "points_rate": 1.0, "risk_score": n % 40, "risk_rules": ["R12", "R31"], "statement_month": booked_on[:7],
        "ledger_account": "2100-884-01", "export_id": f"X{n * 53:09d}",
    }


PAYMENTS = {p["payment_id"]: p for p in (
    _payment("T-7290", "2026-01-28", "Orchard Print Shop", "Denver", "services", 74.30),
    _payment("T-7301", "2026-03-30", "Harbor Travel", "Miami", "travel", 412.00),
    _payment("T-7312", "2026-04-02", "Greenleaf Grocery", "Boulder", "groceries", 63.18),
    _payment("T-7318", "2026-04-04", "Castell Audio", "Austin", "electronics", 189.50),
    _payment("T-7325", "2026-04-07", "Pine Street Pharmacy", "Boulder", "health", 21.95),
    _payment("T-7342", "2026-04-11", "Parkside Gym", "Boulder", "fitness", 56.25),
    _payment("T-7351", "2026-04-14", "Lumen Power", "Denver", "utilities", 118.40),
    _payment("T-7356", "2026-04-15", "City Garage 4", "Boulder", "parking", 9.00),
    _payment("T-7360", "2026-04-17", "Riverside Books", "Boulder", "books", 32.60),
)}

ACCOUNTS = {"A-3310": {
    "account_id": "A-3310", "customer_id": "C-2041", "customer_name": "Elena Marsh", "type": "checking", "status": "active",
    "opened_on": "2019-06-03", "balance": 1284.17, "available": 1284.17, "currency": "USD", "overdraft_limit": 500.00,
    "overdraft_rate": 14.9, "interest_rate": 0.1, "last_salary": 3150.00, "last_salary_on": "2026-04-02",
    "salary_from": "Boulder School District", "standing_orders": 4, "direct_debits": 6, "cards": 1, "card_last4": "5521",
    "loan_id": "LN-88", "branch": "Boulder Main", "branch_code": "0417", "routing_number": "000000000",
    "statement_day": 28, "statement_form": "online", "last_statement_on": "2026-03-28", "language": "en",
    "tax_form": "1099-INT", "risk_class": "low", "review_due_on": "2027-06-03", "segment": "private",
    "ledger_account": "2100-884-01", "gl_unit": "RB-04", "migration_batch": "2023-11", "source_system": "CORE2",
    "record_version": 58,
}}

DISPUTES: dict[str, dict] = {}
CLOCK = {"today": FIRST_DAY}


def reset() -> None:
    DISPUTES.clear()
    CLOCK["today"] = FIRST_DAY


def today() -> str:
    return CLOCK["today"]


def next_day() -> None:
    CLOCK["today"] = days_after(today(), 1)


def _get(table: dict, record_id: str, what: str) -> dict:
    if record_id not in table:
        raise BankError(f"no {what} {record_id} on file")
    return dict(table[record_id])


def read_account(account_id: str) -> dict:
    return _get(ACCOUNTS, account_id, "account")


def read_payment(payment_id: str) -> dict:
    return _get(PAYMENTS, payment_id, "payment")


def read_dispute(dispute_id: str) -> dict:
    return _get(DISPUTES, dispute_id, "dispute")


def open_dispute(payment_id: str, reason: str) -> dict:
    """Open one dispute. A payment can be disputed once, and only for 60 days."""
    payment = read_payment(payment_id)
    for dispute in DISPUTES.values():
        if dispute["payment_id"] == payment_id:
            raise BankError(f"{payment_id} is already disputed, see {dispute['dispute_id']}")
    if payment["dispute_until"] < today():
        raise BankError(f"the {DISPUTE_DAYS} days to dispute it ended on {payment['dispute_until']}")
    dispute_id = f"D-{501 + len(DISPUTES)}"
    DISPUTES[dispute_id] = {
        "dispute_id": dispute_id, "payment_id": payment_id, "customer_id": payment["customer_id"],
        "merchant": payment["merchant"], "merchant_id": payment["merchant_id"], "amount": payment["amount"],
        "currency": payment["currency"], "reason": reason, "opened_on": today(),
        "papers_due": days_after(today(), PAPERS_DAYS.get(payment["merchant_category"], 14)), "status": "open",
        "team": "card disputes", "queue": "CD-2", "letter": f"letters/{dispute_id}.pdf", "ledger_hold": payment["amount"],
    }
    return dict(DISPUTES[dispute_id])


def pay_back(dispute_id: str) -> None:
    """What the dispute team does when it agrees with the customer."""
    if dispute_id not in DISPUTES:
        raise BankError(f"no dispute {dispute_id} on file")
    DISPUTES[dispute_id]["status"] = "paid back"
