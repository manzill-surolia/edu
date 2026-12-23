"""
What the email desk looks things up in: who may write about a claim, what was paid on it before, the report on new
damage, and the bookings on a customer's account.

Nothing here changes, so there is nothing to reset: a new payment goes to PAYMENTS in store.py. Invoices and quotes name
a piece of work with the same word ("drying"), so code can see that two of them mean the same work.
"""

from __future__ import annotations

from backend import store

INVOICES = {  # claim -> the lines of its invoice, and what the desk has paid of each one
    "CL-307": [{"work": "pipe", "billed": 500.00, "paid": 500.00}, {"work": "drying", "billed": 250.00, "paid": 0.00}],
    "CL-308": [{"work": "glass", "billed": 400.00, "paid": 400.00}, {"work": "boarding up", "billed": 80.00, "paid": 0.00}],
}
WHY_SHORT = {
    "CL-307": "Page 2 of the invoice was not read in. The shop has not started the drying, because it was not paid.",
    "CL-308": "The line was typed in as $0.",
}
DAMAGE_REPORTS = {
    "CL-307": {"claim_id": "CL-307", "date": "2026-12-21", "photos": 4, "confirmed": True,
               "found": "The kitchen wall is wet and the plaster is loose.",
               "cause": "The wall was never dried.",
               "to_pay": [{"work": "drying", "amount": 250.00}, {"work": "plaster", "amount": 370.00}]},
}
BOOKINGS = {
    "C-16": [{"booking": "B-61", "date": "2026-12-01", "what": "December premium", "amount": 64.00},
             {"booking": "B-62", "date": "2026-12-01", "what": "December premium", "amount": 64.00},
             {"booking": "B-66", "date": "2026-12-04", "what": "B-62 taken back", "amount": -64.00}],
}
EARLIER_EMAILS = {"CL-307": ["2026-12-18", "2026-12-20"]}


def identify(sender: str, policy_id: str, claim_id: str) -> dict:
    """Does this policy belong to the claim, and did the email come from the address on file for it? "No" is an answer
    too, with the reason. It never tells which address is on file. An address can be faked: a real insurer would take
    it from a sign-in, or send a code to it."""
    policy, claim = store.POLICIES.get(policy_id), store.claim(claim_id)
    if policy is None or claim["policy_id"] != policy_id:
        return {"verified_status": False, "reason": f"policy {policy_id} is not the policy of {claim_id}"}
    customer = store.CUSTOMERS[policy["customer_id"]]
    if customer["email"] != sender:
        return {"verified_status": False, "reason": f"the email did not come from the address on file for {policy_id}"}
    return {"verified_status": True, "customer_id": customer["customer_id"], "name": customer["name"], "claim": claim}


def payments(claim_id: str) -> dict:
    """The invoice line by line: billed, paid, and what is still to pay."""
    if claim_id not in INVOICES:
        raise LookupError(f"no earlier payment on file for {claim_id}")
    lines = INVOICES[claim_id]
    return {"claim_id": claim_id, "invoice": [dict(line) for line in lines], "why_short": WHY_SHORT.get(claim_id),
            "to_pay": [{"work": x["work"], "amount": x["billed"] - x["paid"]} for x in lines if x["billed"] > x["paid"]]}


def paid_before(claim_id: str) -> float:
    return sum(line["paid"] for line in INVOICES.get(claim_id, []))


def damage_report(claim_id: str) -> dict:
    """What the photos of new damage show, and the quote for repairing it, line by line."""
    if claim_id not in DAMAGE_REPORTS:
        raise LookupError(f"no report on new damage for {claim_id}")
    return dict(DAMAGE_REPORTS[claim_id])


def bookings(customer_id: str) -> dict:
    """What was booked on the customer's account this month, corrections included."""
    return {"customer_id": customer_id, "bookings": [dict(b) for b in BOOKINGS.get(customer_id, [])]}
