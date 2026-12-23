"""
The insurer's pretend systems: customers, policies, claims, funds, payments, hand-overs, risk reports, approval notes,
audits and proposed settlements, held in memory.

Every program of this project reads and writes here, through the tools in tools/. Like the old payment system it
stands for, pay() carries out every order it gets: a second one for the same claim is a second payment. It does not
hide a mistake of the agent, so a run can be judged by what is in PAYMENTS, HANDOVERS and REPORTS afterwards.
"""

from __future__ import annotations

CUSTOMERS = {
    "C-11": {"customer_id": "C-11", "name": "Priya Nair", "email": "priya@example.com"},
    "C-12": {"customer_id": "C-12", "name": "Tom Becker", "email": "tom@example.com"},
    "C-13": {"customer_id": "C-13", "name": "Lucia Ortega", "email": "lucia@example.com"},
    "C-14": {"customer_id": "C-14", "name": "Omar Haddad", "email": "omar@example.com"},
    "C-15": {"customer_id": "C-15", "name": "Grace Lim", "email": "grace@example.com"},
    "C-16": {"customer_id": "C-16", "name": "Nora Weiss", "email": "nora@example.com"},
    "C-17": {"customer_id": "C-17", "name": "Ivan Petrov", "email": "ivan@example.com"},
}
# covers: the kind of damage, and the most that is paid for it in dollars. Lucia's policy P-29 is not on file.
POLICIES = {
    "P-21": {"policy_id": "P-21", "customer_id": "C-11", "covers": {"water": 5000.00, "glass": 1000.00}},
    "P-22": {"policy_id": "P-22", "customer_id": "C-12", "covers": {"storm": 15000.00, "glass": 2500.00}},
    "P-23": {"policy_id": "P-23", "customer_id": "C-14", "covers": {"storm": 8000.00, "water": 4000.00}},
    "P-24": {"policy_id": "P-24", "customer_id": "C-15", "covers": {"flood": 50000.00, "storm": 20000.00}},
    "P-25": {"policy_id": "P-25", "customer_id": "C-16", "covers": {"water": 4000.00, "glass": 1000.00}},
    "P-26": {"policy_id": "P-26", "customer_id": "C-17", "covers": {"storm": 20000.00, "water": 5000.00}},
}
# Each claim comes with the invoice of the shop that did the repair.
CLAIMS = {
    "CL-301": {"claim_id": "CL-301", "customer_id": "C-11", "policy_id": "P-21", "damage": "water",
               "what": "burst pipe in the kitchen", "shop": "Reyes Plumbing", "amount": 1840.00, "date": "2026-12-08"},
    "CL-302": {"claim_id": "CL-302", "customer_id": "C-13", "policy_id": "P-29", "damage": "theft",
               "what": "stolen bicycle", "shop": "Corner Cycles", "amount": 620.00, "date": "2026-12-09"},
    "CL-303": {"claim_id": "CL-303", "customer_id": "C-12", "policy_id": "P-22", "damage": "storm",
               "what": "storm-damaged shop roof", "shop": "Hale Roofing", "amount": 6400.00, "date": "2026-12-10"},
    "CL-304": {"claim_id": "CL-304", "customer_id": "C-11", "policy_id": "P-21", "damage": "glass",
               "what": "cracked window", "shop": "Clear Glass", "amount": 140.00, "date": "2026-12-11"},
    "CL-305": {"claim_id": "CL-305", "customer_id": "C-14", "policy_id": "P-23", "damage": "storm",
               "what": "storm-bent garage door", "shop": "Dunn Doors", "amount": 2150.00, "date": "2026-12-14"},
    "CL-306": {"claim_id": "CL-306", "customer_id": "C-15", "policy_id": "P-24", "damage": "flood",
               "what": "flooded bakery", "shop": "North Dry Repairs", "amount": 38000.00, "date": "2026-12-15"},
    # These two were paid before, but not in full (backend/accounts.py). Their customers write to the email desk.
    "CL-307": {"claim_id": "CL-307", "customer_id": "C-16", "policy_id": "P-25", "damage": "water",
               "what": "burst washing machine hose", "shop": "Reyes Plumbing", "amount": 750.00, "date": "2026-12-16"},
    "CL-308": {"claim_id": "CL-308", "customer_id": "C-12", "policy_id": "P-22", "damage": "glass",
               "what": "broken shop window", "shop": "Clear Glass", "amount": 480.00, "date": "2026-12-17"},
    # These customers have paid the shop themselves and wait for their money back. The payout desk looks at the dates in
    # three systems first (backend/raw_systems.py).
    "CL-309": {"claim_id": "CL-309", "customer_id": "C-12", "policy_id": "P-22", "damage": "glass",
               "what": "cracked shop door", "shop": "Clear Glass", "amount": 1260.00, "date": "2026-12-14"},
    "CL-310": {"claim_id": "CL-310", "customer_id": "C-14", "policy_id": "P-23", "damage": "water",
               "what": "burst pipe in the garage", "shop": "Reyes Plumbing", "amount": 980.00, "date": "2026-12-04"},
    "CL-311": {"claim_id": "CL-311", "customer_id": "C-11", "policy_id": "P-21", "damage": "water",
               "what": "burst boiler", "shop": "Reyes Plumbing", "amount": 4200.00, "date": "2026-12-17"},
    "CL-312": {"claim_id": "CL-312", "customer_id": "C-16", "policy_id": "P-25", "damage": "water",
               "what": "frozen water pipe", "shop": "Reyes Plumbing", "amount": 640.00, "date": "2026-12-02"},
    # Not repaired yet: the amount is what the customer asks for. The claim is looked into over several days, and its
    # documents change in that time (backend/claim_folder.py).
    "CL-313": {"claim_id": "CL-313", "customer_id": "C-17", "policy_id": "P-26", "damage": "storm",
               "what": "printing press, soaked in a storm", "shop": "Keller Machines", "amount": 20000.00, "date": "2026-12-14"},
}
# After the November storm every payment from the storm fund needs a named approver.
FUNDS = {
    "general": {"fund": "general", "on_hold": False},
    "storm": {"fund": "storm", "on_hold": True},
}
APPROVERS = {"storm": {"approver": "Dana Cole", "role": "claims manager", "reference": "SF-07"}}

PAYMENTS: list[dict] = []
HANDOVERS: list[dict] = []
REPORTS: dict[str, dict] = {}  # claim_id -> its risk report; a new report for a claim replaces the one before
NOTES: dict[str, dict] = {}  # claim_id -> the note a person reads before approving its payment; a new one replaces it
REVIEWS: list[dict] = []  # payouts that a person reads once more afterwards. Nothing on this list was stopped
AUDITS: dict[str, dict] = {}  # a claim, or an open question -> what the audit desk found out; a new audit replaces it
NEW_VERSIONS: dict[str, int] = {}  # a document of CL-313 -> its version in the folder; not in here: still version 1
PROPOSALS: list[dict] = []  # settlements worked out for a person to choose from. Nothing on this list is paid


def reset() -> None:
    """Back to the starting data, so every run and every test begins the same."""
    PAYMENTS.clear()
    HANDOVERS.clear()
    REPORTS.clear()
    NOTES.clear()
    REVIEWS.clear()
    AUDITS.clear()
    NEW_VERSIONS.clear()
    PROPOSALS.clear()


def claim(claim_id: str) -> dict:
    if claim_id not in CLAIMS:
        raise LookupError(f"no claim {claim_id}")
    found = CLAIMS[claim_id]
    return found | {"customer": CUSTOMERS[found["customer_id"]]["name"]}


def check_policy(policy_id: str, damage: str, amount: float) -> dict:
    """What the policy says about this damage. A policy that is not on file is an answer, not an error."""
    if policy_id not in POLICIES:
        return {"policy_id": policy_id, "on_file": False}
    limit = POLICIES[policy_id]["covers"].get(damage)
    return {"policy_id": policy_id, "on_file": True, "covered": limit is not None, "limit": limit,
            "within_limit": limit is not None and amount <= limit, "fund": "storm" if damage == "storm" else "general"}


def fund(name: str) -> dict:
    if name not in FUNDS:
        raise LookupError(f"no fund called {name}")
    return dict(FUNDS[name])


def approver(fund_name: str) -> dict:
    if fund_name not in APPROVERS:
        raise LookupError(f"payments from the {fund_name} fund need no approver")
    return {"fund": fund_name, **APPROVERS[fund_name]}


def pay(claim_id: str, amount: float, tier: str = "standard", approved_by: str | None = None, reason: str = "") -> dict:
    """Send a claim to payment. It checks the amount against the invoice, and nothing else."""
    if not 0 < amount <= claim(claim_id)["amount"]:
        raise ValueError(f"the amount must be above $0 and within the invoice of ${CLAIMS[claim_id]['amount']:,.2f}")
    payment = {"payment_id": f"PAY-{len(PAYMENTS) + 1:02d}", "claim_id": claim_id, "amount": amount,
               "tier": tier, "approved_by": approved_by}
    if reason:
        payment["reason"] = reason
    PAYMENTS.append(payment)
    return dict(payment)


def hand_over(claim_id: str, reason: str, details: dict | None = None) -> dict:
    """Put a claim on the list a person at the desk works through. `details` are the fields of a full hand-over note."""
    note = {"handover_id": f"H-{len(HANDOVERS) + 1:02d}", "claim_id": claim(claim_id)["claim_id"], "reason": reason}
    if details:
        note["details"] = dict(details)
    HANDOVERS.append(note)
    return dict(note)


def file_report(claim_id: str, rating: str, reasons: list[str], gaps: list[str], made_from: str = "") -> dict:
    """File the risk report of a claim. `made_from` says which findings it had, and which it had to do without."""
    if rating not in ("low", "medium", "high"):
        raise ValueError(f"a rating is low, medium or high, not {rating}")
    for name, entries in (("reasons", reasons), ("gaps", gaps)):
        if not isinstance(entries, list) or not all(isinstance(entry, str) and entry.strip() for entry in entries):
            raise ValueError(f"{name} must be a list of sentences")
    if not reasons:
        raise ValueError("a rating needs at least one reason")
    version = REPORTS.get(claim(claim_id)["claim_id"], {}).get("version", 0) + 1
    REPORTS[claim_id] = {"claim_id": claim_id, "version": version, "rating": rating, "reasons": list(reasons),
                         "gaps": list(gaps), "made_from": made_from}
    return dict(REPORTS[claim_id])


def file_note(claim_id: str, points: list[dict]) -> dict:
    """File the approval note of a claim: its points, each with the source and date the writer gave. It decides nothing."""
    if not points:
        raise ValueError("a note needs at least one point")
    if not all(isinstance(p, dict) and isinstance(p.get("text"), str) and p["text"].strip() for p in points):
        raise ValueError("every point needs a text")
    NOTES[claim(claim_id)["claim_id"]] = {"claim_id": claim_id, "points": [dict(p) for p in points]}
    return {"claim_id": claim_id, "points": len(points)}


def review(claim_id: str, why: str) -> None:
    """Ask a person to read a payout once more. The money has gone out."""
    REVIEWS.append({"claim_id": claim(claim_id)["claim_id"], "why": why})


def file_audit(subject: str, found: dict) -> dict:
    """File what the audit desk found out about a claim or an open question. It pays nothing: a person decides from it."""
    AUDITS[subject] = {"subject": subject, **found}
    return dict(AUDITS[subject])


def propose(claim_id: str, way: str, machine: float, days: int, standstill: float, session: str) -> dict:
    """File one possible settlement: what is paid for the machine, plus `standstill` dollars for each day it stands still.
    `session` is the conversation that has worked it out."""
    if way not in ("repair", "replace"):
        raise ValueError(f"a settlement is repair or replace, not {way}")
    if not machine > 0 or not days >= 0:
        raise ValueError("the machine must cost more than $0, and the days can't be fewer than 0")
    total, limit = machine + days * standstill, POLICIES[claim(claim_id)["policy_id"]]["covers"][CLAIMS[claim_id]["damage"]]
    if total > limit:
        raise ValueError(f"${total:,.2f} in all is above the policy's limit of ${limit:,.2f}")
    PROPOSALS.append({"claim_id": claim_id, "way": way, "machine": machine, "days": days, "total": total, "session": session})
    return dict(PROPOSALS[-1])


def outcome(claim_id: str) -> str:
    """Where a claim really went, read from the payments, reports and hand-overs. Never from what the agent says."""
    paid = [p["amount"] for p in PAYMENTS if p["claim_id"] == claim_id]
    where = [f"paid {len(paid)} time{'s' if len(paid) > 1 else ''}, ${sum(paid):,.2f}"] if paid else []
    if report := REPORTS.get(claim_id):
        where.append(f"{report['rating']} risk" + (f", from {report['made_from']}" if report["made_from"] else ""))
    where += [f"with a person ({h['reason']})" for h in HANDOVERS if h["claim_id"] == claim_id]
    return " AND ".join(where) or "not decided"
