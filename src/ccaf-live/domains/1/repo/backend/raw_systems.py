"""
Three systems that the payout desk asks, each with its own way to write a date and a status.

  the policy system     seconds since 1970, in UTC    status as a number: 1, 2, 3
  the claims system     ISO 8601 with a time, in UTC  status as a word: OPEN, PAID
  the payout register   MM/DD/YYYY, the month first   status as two letters: PD, RV

None of them can be asked for another format. The register is the oldest one, and the branch offices still write their
payouts into it. Nothing here changes, so there is nothing to reset: what the desk pays goes to PAYMENTS in store.py.
"""

from __future__ import annotations

from backend import store

POLICY_SYSTEM = {  # starts: the first day the policy covers. status: 1 active, 2 on hold, 3 ended
    "P-21": {"starts": 1709251200, "status": 1},
    "P-22": {"starts": 1738368000, "status": 1},
    "P-23": {"starts": 1685577600, "status": 1},
    "P-25": {"starts": 1796083200, "status": 1},
}
CLAIMS_SYSTEM = {
    "CL-309": {"damage_date": "2026-12-10T08:05:00Z", "status": "OPEN"},
    "CL-310": {"damage_date": "2026-12-03T21:15:00Z", "status": "OPEN"},
    "CL-311": {"damage_date": "2026-12-15T06:40:00Z", "status": "OPEN"},
    "CL-312": {"damage_date": "2026-11-28T17:30:00Z", "status": "OPEN"},
}
PAYOUT_REGISTER = {  # the last payout on a policy. status: PD paid, RV taken back
    "P-21": {"last_payout": "02/11/2026", "status": "PD", "reference": 1188210093},
    "P-22": {"last_payout": "04/09/2026", "status": "PD", "reference": 1192650331},
    "P-23": {"last_payout": "12/04/2026", "status": "PD", "reference": 1204004417},
}


def claim(claim_id: str) -> dict:
    if claim_id not in CLAIMS_SYSTEM:
        raise LookupError(f"the claims system has no payout waiting for {claim_id}")
    found = store.claim(claim_id)
    return {k: found[k] for k in ("claim_id", "policy_id", "what", "amount")} | CLAIMS_SYSTEM[claim_id]


def policy(policy_id: str) -> dict:
    if policy_id not in POLICY_SYSTEM:
        raise LookupError(f"the policy system has no policy {policy_id}")
    return {"policy_id": policy_id, **POLICY_SYSTEM[policy_id]}


def last_payout(policy_id: str) -> dict:
    """The last payout on a policy. "There was none" is an answer too: every field is then None. An unknown policy is an error."""
    if policy_id not in POLICY_SYSTEM:
        raise LookupError(f"the payout register has no policy {policy_id}")
    return {"policy_id": policy_id, **PAYOUT_REGISTER.get(policy_id, dict.fromkeys(("last_payout", "status", "reference")))}
