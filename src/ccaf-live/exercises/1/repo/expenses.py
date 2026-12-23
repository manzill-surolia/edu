"""
The pretend expense system the tools talk to: claims, payments and manager tickets, held in memory.

It raises ordinary Python exceptions when something goes wrong. Step 3 turns those into error responses
Claude can act on. It does NOT check the $500 limit: step 4 enforces that with a hook.
"""

from __future__ import annotations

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
TICKETS: list[dict] = []
OUTAGES: dict[str, int] = {}  # tool name -> how many of its next calls time out (used by the tests)


class PolicyError(Exception):
    """The request is well formed and allowed for this person, but company policy says no."""


def reset() -> None:
    """Back to the starting data, so one page can run several cases."""
    CLAIMS.clear()
    for expense_id, employee, month, category, amount, receipt in _CLAIMS:
        CLAIMS[expense_id] = {"expense_id": expense_id, "employee_id": employee, "month": month, "category": category,
                              "amount": amount, "receipt": receipt, "status": "submitted"}
    PAYMENTS.clear()
    TICKETS.clear()
    OUTAGES.clear()


def _connect(tool: str) -> None:
    if OUTAGES.get(tool, 0) > 0:
        OUTAGES[tool] -= 1
        raise TimeoutError("The expense system did not answer in time.")


def _own_claim(expense_id: str) -> dict:
    if expense_id not in CLAIMS:
        raise LookupError(f"There is no claim {expense_id}. Use search_expenses to find the right id.")
    if CLAIMS[expense_id]["employee_id"] != ME:
        raise PermissionError(f"{expense_id} belongs to another employee. You can only see your own claims.")
    return CLAIMS[expense_id]


def get_expense(expense_id: str) -> dict:
    _connect("get_expense")
    return dict(_own_claim(expense_id))


def search_expenses(employee_id: str, month: str) -> dict:
    _connect("search_expenses")
    if employee_id != ME:
        raise PermissionError("You can only list your own claims.")
    found = [c for c in CLAIMS.values() if c["employee_id"] == employee_id and c["month"] == month]
    return {"claims": [{"expense_id": c["expense_id"], "amount": c["amount"]} for c in found]}


def approve_reimbursement(expense_id: str, amount: float) -> dict:
    _connect("approve_reimbursement")
    claim = _own_claim(expense_id)
    if amount != claim["amount"]:
        raise ValueError(f"amount must be the claim's exact amount, {claim['amount']:.2f}, not {amount}.")
    if claim["status"] == "paid":  # so a repeated call can never pay twice
        raise PolicyError(f"{expense_id} has already been paid.")
    if amount > RECEIPT_NEEDED_OVER and not claim["receipt"]:
        raise PolicyError(f"Claims over ${RECEIPT_NEEDED_OVER} need a receipt, and {expense_id} has none.")
    claim["status"] = "paid"
    PAYMENTS.append({"payment_id": f"P-{len(PAYMENTS) + 1:03d}", "expense_id": expense_id, "amount": amount})
    return dict(PAYMENTS[-1])


def escalate_to_manager(expense_id: str, reason: str) -> dict:
    _connect("escalate_to_manager")
    _own_claim(expense_id)
    for ticket in TICKETS:  # one open ticket per claim, however often it is escalated
        if ticket["expense_id"] == expense_id:
            return dict(ticket)
    TICKETS.append({"ticket_id": f"M-{len(TICKETS) + 1:03d}", "expense_id": expense_id, "reason": reason})
    return dict(TICKETS[-1])


TOOL_FUNCS = {"get_expense": get_expense, "search_expenses": search_expenses,
              "approve_reimbursement": approve_reimbursement, "escalate_to_manager": escalate_to_manager}
reset()
