"""
What a risk report and an approval note are made from: the policies' clauses, the insured buildings, the trade
register's entries on repair shops, and an archive of incidents.

Nothing here changes, so there is nothing to reset. The archive stands for a slow outside service. For an area in
NO_ANSWER it raises TimeoutError every time, without any waiting. An area where nothing happened gives an empty list:
that is an answer, and a timeout is not.
"""

from __future__ import annotations

from backend import store

BUILDINGS = {
    "P-21": {"policy_id": "P-21", "area": "Old Town", "what": "flat", "built": 1974, "roof_renewed": 2009},
    "P-22": {"policy_id": "P-22", "area": "Harbour", "what": "boat shop", "built": 1961, "roof_renewed": 2015},
    "P-23": {"policy_id": "P-23", "area": "Riverside", "what": "house with a garage", "built": 1998, "roof_renewed": 1998},
    "P-24": {"policy_id": "P-24", "area": "Riverside", "what": "bakery", "built": 1987, "roof_renewed": 2020},
}
CLAUSES = {
    "P-21": [{"clause": "3.1", "text": "Water from a burst pipe is covered. Slow leaks are not."}],
    "P-22": [{"clause": "4.2", "text": "Storm damage to a roof is covered when the roof is less than 20 years old."}],
    "P-23": [{"clause": "4.6", "text": "Storm damage to garages and their doors is covered."}],
    "P-24": [{"clause": "5.3", "text": "Flood damage is covered. Stock kept below ground level is not."}],
}
INCIDENTS = [
    {"incident_id": "IN-41", "damage": "storm", "area": "Harbour", "date": "2026-11-24", "source": "city damage register",
     "text": "The storm of 23 November damaged 14 roofs at the harbour."},
    {"incident_id": "IN-44", "damage": "storm", "area": "Harbour", "date": "2026-12-02", "source": "insurers' notice board",
     "text": "Two repair firms sent invoices for harbour roofs that the storm had not damaged."},
    {"incident_id": "IN-46", "damage": "storm", "area": "Riverside", "date": "2026-11-24", "source": "city damage register",
     "text": "The storm of 23 November damaged fences and garages along the river."},
    {"incident_id": "IN-48", "damage": "flood", "area": "Riverside", "date": "2026-12-13", "source": "river authority",
     "text": "The river stayed below the flood mark in December."},
]
DAMAGE = ("water", "storm", "flood", "fire", "glass", "theft")  # the kinds the archive knows
NO_ANSWER = {"Riverside"}
# The trade register keeps old entries. Only the date says which one is about today.
SHOPS = {
    "Hale Roofing": [
        {"date": "2021-05-10", "source": "trade register", "text": "Hale Roofing was warned for sending one invoice twice."},
        {"date": "2026-10-02", "source": "trade register", "text": "Hale Roofing passed the yearly check of its invoices."}],
    "Reyes Plumbing": [
        {"date": "2026-09-14", "source": "trade register", "text": "Reyes Plumbing passed the yearly check of its invoices."}],
}


def claim_file(claim_id: str) -> dict:
    """The claim with the area of the insured building. That is where a subagent starts."""
    claim = store.claim(claim_id)
    return claim | {"area": BUILDINGS.get(claim["policy_id"], {}).get("area")}


def policy(policy_id: str) -> dict:
    """What the policy covers, up to which amount, and its clauses. Not on file is an answer, not an error."""
    if policy_id not in store.POLICIES:
        return {"policy_id": policy_id, "on_file": False}
    return {"policy_id": policy_id, "on_file": True, "covers": dict(store.POLICIES[policy_id]["covers"]),
            "clauses": list(CLAUSES.get(policy_id, []))}


def building(policy_id: str) -> dict:
    if policy_id not in BUILDINGS:
        raise LookupError(f"no building on file for policy {policy_id}")
    return dict(BUILDINGS[policy_id])


def shop(name: str) -> list[dict]:
    """What the trade register has on a repair shop, oldest first. An empty list: nothing is on record."""
    return [dict(entry) for entry in SHOPS.get(name, [])]


def search_archive(damage: str, area: str) -> list[dict]:
    """Incidents of one kind in one area, oldest first. A kind or an area it doesn't know is an error, not an empty list."""
    if damage not in DAMAGE:
        raise LookupError(f"no kind of damage called {damage}")
    if area not in {b["area"] for b in BUILDINGS.values()}:
        raise LookupError(f"no area called {area}")
    if area in NO_ANSWER:
        raise TimeoutError("no answer from the archive in 10 seconds")
    return [dict(i) for i in INCIDENTS if i["damage"] == damage and i["area"] == area]
