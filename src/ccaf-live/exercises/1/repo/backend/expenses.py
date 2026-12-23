"""
The expense system the tools talk to: claims, payments and manager tickets, held in memory.

It raises ordinary Python exceptions when something goes wrong; mcp_server/errors.py turns them into error
responses Claude can act on. It does NOT check the $500 limit: hooks/payment_limit.py enforces that.
A real project would call its own expense system here.
"""

from __future__ import annotations

import re

ME = "EMP-12"  # the signed-in employee. It comes from the login, never from Claude or the message text.
RECEIPT_NEEDED_OVER = 25

_CLAIMS = [
    ("EX-204", "EMP-12", "2026-11", "train ticket", 84.50, True),
    ("EX-211", "EMP-12", "2026-11", "taxi", 64.00, False),
    ("EX-215", "EMP-12", "2026-11", "conference pass", 1240.00, True),
    ("EX-220", "EMP-12", "2026-10", "desk chair", 500.00, True),
    ("EX-301", "EMP-31", "2026-11", "hotel", 320.00, True),
]
CLAIMS: dict[str, dict] = {}
PAYMENTS: list[dict] = []
TICKETS: list[dict] = []  # filled by escalation/workflow.py
OUTAGES: dict[str, int] = {}  # tool name -> how many of its next calls time out, to try out the error path


class PolicyError(Exception):
    """The request is well formed and allowed for this person, but company policy says no."""


def reset() -> None:
    """Back to the starting data, so one run can go through several cases."""
    CLAIMS.clear()
    for expense_id, employee, month, category, amount, receipt in _CLAIMS:
        CLAIMS[expense_id] = {"expense_id": expense_id, "employee_id": employee, "month": month, "category": category,
                              "amount": amount, "receipt": receipt, "status": "submitted"}
    PAYMENTS.clear()
    TICKETS.clear()
    OUTAGES.clear()


def connect(tool: str) -> None:
    """Every tool passes here first, so a test can make its next calls time out."""
    if OUTAGES.get(tool, 0) > 0:
        OUTAGES[tool] -= 1
        raise TimeoutError("The expense system did not answer in time.")


def own_claim(expense_id: str) -> dict:
    """The claim, if it exists and belongs to the signed-in employee."""
    if expense_id not in CLAIMS:
        raise LookupError(f"There is no claim {expense_id}. Use search_expenses to find the right id.")
    if CLAIMS[expense_id]["employee_id"] != ME:
        raise PermissionError(f"{expense_id} belongs to another employee. You can only see your own claims.")
    return CLAIMS[expense_id]


def get_expense(expense_id: str) -> dict:
    connect("get_expense")
    return dict(own_claim(expense_id))


def search_expenses(employee_id: str, month: str) -> dict:
    connect("search_expenses")
    if employee_id != ME:
        raise PermissionError("You can only list your own claims.")
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):  # else a typo looks like "no claims that month"
        raise ValueError(f"month must be YYYY-MM, for example 2026-11, not {month}.")
    found = [c for c in CLAIMS.values() if c["employee_id"] == employee_id and c["month"] == month]
    return {"claims": [{"expense_id": c["expense_id"], "category": c["category"], "amount": c["amount"]} for c in found]}


def approve_reimbursement(expense_id: str, amount: float) -> dict:
    connect("approve_reimbursement")
    claim = own_claim(expense_id)
    if amount != claim["amount"]:
        raise ValueError(f"amount must be the claim's exact amount, {claim['amount']:.2f}, not {amount}.")
    if claim["status"] == "paid":  # so a repeated call can never pay twice
        raise PolicyError(f"{expense_id} has already been paid.")
    if amount > RECEIPT_NEEDED_OVER and not claim["receipt"]:
        raise PolicyError(f"Claims over ${RECEIPT_NEEDED_OVER} need a receipt, and {expense_id} has none.")
    claim["status"] = "paid"
    PAYMENTS.append({"payment_id": f"P-{len(PAYMENTS) + 1:03d}", "expense_id": expense_id, "amount": amount})
    return dict(PAYMENTS[-1])


reset()
