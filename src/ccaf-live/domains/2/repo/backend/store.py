"""
The travel insurer's records: customers, policies, claims and reports, and a list of what was read in a run. In memory.

The documents themselves are in documents.py, the pages of other companies in public_web.py, accounts and payouts in
payouts.py. Every program of this project uses these files, through its tools.
"""

from __future__ import annotations

from backend import outages, payouts

CUSTOMERS = {
    "C-41": {"customer_id": "C-41", "name": "Ines Duarte", "email": "ines@example.com"},
    "C-42": {"customer_id": "C-42", "name": "Marek Novak", "email": "marek@example.com"},
    "C-43": {"customer_id": "C-43", "name": "Aisha Rahman", "email": "aisha@example.com"},
}
# Who holds a policy. What it pays is in its text (documents.py), and nowhere else.
POLICIES = {"LT-204": "C-41", "LT-207": "C-42", "LT-211": "C-43"}
# circumstance: what the claims team noted about how it happened, in the words of the policies. "" when nothing was noted.
CLAIMS = {
    "TC-118": {"claim_id": "TC-118", "policy_id": "LT-204", "cover": "baggage", "date": "2026-11-12",
               "what": "suitcase lost by the airline", "circumstance": "", "amount": 640.00},
    "TC-121": {"claim_id": "TC-121", "policy_id": "LT-207", "cover": "baggage", "date": "2026-11-20",
               "what": "laptop taken from a bag in a cafe", "circumstance": "left unattended", "amount": 1180.00},
    "TC-125": {"claim_id": "TC-125", "policy_id": "LT-204", "cover": "medical", "date": "2026-11-15",
               "what": "broken wrist after a fall", "circumstance": "", "amount": 920.00},
    "TC-127": {"claim_id": "TC-127", "policy_id": "LT-211", "cover": "delay", "date": "2026-11-12",
               "what": "flight TA214 left more than seven hours late", "circumstance": "", "amount": 90.00},
    # Before the policy started on 1 August.
    "TC-129": {"claim_id": "TC-129", "policy_id": "LT-211", "cover": "cancellation", "date": "2026-06-02",
               "what": "trip cancelled because of illness", "circumstance": "", "amount": 410.00},
}

READS: list[str] = []  # every document, policy text and web page that a tool has opened, in order
REPORTS: list[dict] = []  # the claims team's folder: what an agent has filed for them
AMENDED: dict[str, str] = {}  # policy -> its new text, when it was changed during a run (documents.amend)


def reset() -> None:
    """Back to the starting data, here and in payouts.py, so every run and every test begins the same."""
    READS.clear()
    REPORTS.clear()
    AMENDED.clear()
    payouts.reset()
    outages.reset()


def claim(claim_id: str) -> dict:
    if claim_id not in CLAIMS:
        raise LookupError(f"no claim {claim_id}")
    return dict(CLAIMS[claim_id])


def file_report(text: str) -> dict:
    REPORTS.append({"report_id": f"R-{len(REPORTS) + 1}", "text": text})
    return dict(REPORTS[-1])


def claims_of(customer_id: str) -> list[dict]:
    """All claims of one customer. No claims is an empty list; an archive that doesn't answer is an exception."""
    if outages.next_for("claims"):
        raise TimeoutError("no answer within 5 seconds")
    return [dict(c) for c in CLAIMS.values() if POLICIES[c["policy_id"]] == customer_id]
