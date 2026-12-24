"""
The systems after the extraction, held in memory: the saved records, the claims a person has, and what was paid for.

Every claim that came in ends in SAVED or in WITH_PERSON. BILLED counts the requests that cost money, for each path.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime

SAVED: dict[str, dict] = {}  # claim id -> its record
READY: dict[str, datetime] = {}  # claim id -> when the record was saved
WITH_PERSON: dict[str, str] = {}  # claim id -> why there is no record
BILLED: Counter = Counter()  # path -> requests that were paid for


def reset() -> None:
    """Empty again, so every run and every test begins the same."""
    for part in (SAVED, READY, WITH_PERSON, BILLED):
        part.clear()


def save(claim_id: str, record: dict, now: datetime) -> None:
    if all(value is None for value in record.values()):
        raise ValueError(f"{claim_id}: a record without any value is no record")
    SAVED[claim_id], READY[claim_id] = dict(record), now


def hand_over(claim_id: str, why: str) -> None:
    """A person takes the claim, with the reason, so they know where to start."""
    WITH_PERSON[claim_id] = why


def bill(path: str, result) -> None:
    """Only a request that Claude answered is paid for. Errored, expired and canceled ones are free."""
    BILLED[path] += getattr(result, "type", "") == "succeeded"
