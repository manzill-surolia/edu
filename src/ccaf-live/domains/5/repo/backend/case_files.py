"""
Elena Marsh's complaint K-118: five issues, and a file of log entries for each one.

An investigator gets the file of its own issue. One or two entries of a file explain the issue, and the others are
routine, as in a real log. Every entry has a number, so a finding can say which entry it rests on.
"""

from __future__ import annotations

COMPLAINT = "K-118"

# What went wrong, as (day, system, text). The routine entries around it are added below.
_KEY = {
    "overdraft fee": [
        ("2026-04-01", "ledger", "Rent of $1,450.00 left the account at 06:00. Balance after it: -$212.40."),
        ("2026-04-01", "fees", "Overdraft fee of $35.00 charged at 06:05. The salary was booked one day late, after a bank holiday."),
    ],
    "new card": [
        ("2026-03-02", "customer data", "New address saved: 18 Alder Court, Boulder."),
        ("2026-03-19", "card centre", "Card ending 5521 sent to 7 Mill Lane, Denver. The card centre still has the old address."),
    ],
    "app access": [
        ("2026-03-23", "app", "Login refused: code sent to a phone that the customer reported as sold on 2026-03-11."),
    ],
    "rent paid twice": [
        ("2026-03-27", "standing orders", "SO-15 created on a phone call: $1,450.00 to Alder Court Homes, on day 1. SO-14 is the same and still runs."),
        ("2026-04-03", "ledger", "Second rent of $1,450.00 left the account, from SO-15."),
    ],
    "loan rate": [
        ("2026-04-09", "loans", "Rate of LN-88 raised from 6.9% to 7.9%: no salary seen in March. The salary came on 2026-04-02."),
    ],
}

_ROUTINE = [
    ("app", "Login from the usual phone. Nothing unusual."),
    ("ledger", "Night run finished. All bookings of the day match."),
    ("customer data", "Contact data read by the night run. No change."),
    ("letters", "Statement put into the online mailbox."),
    ("card centre", "Card status asked by the payment network: active."),
    ("standing orders", "List of standing orders read by the night run."),
    ("fees", "Fee table read. No fee due."),
    ("phone desk", "Customer called about the opening hours of the branch."),
]


def _file(number: int, issue: str) -> list[dict]:
    """20 entries in order of their days: the ones that matter and the routine ones around them."""
    key = _KEY[issue]
    routine = [(f"2026-{3 + i // 11:02d}-{i % 11 * 2 + 5:02d}", *_ROUTINE[(i + number) % len(_ROUTINE)]) for i in range(20 - len(key))]
    entries = sorted(key + routine, key=lambda e: e[0])
    return [{"entry": f"E-{number}{i:02d}", "day": day, "system": system, "text": text}
            for i, (day, system, text) in enumerate(entries, 1)]


CASE_FILES = {issue: _file(number, issue) for number, issue in enumerate(_KEY, 1)}


def case_file(issue: str) -> list[dict]:
    return [dict(entry) for entry in CASE_FILES[issue]]


def as_text(issue: str) -> str:
    return "\n".join(f"{e['entry']} | {e['day']} | {e['system']} | {e['text']}" for e in CASE_FILES[issue])


def cause_entries(issue: str) -> set[str]:
    """The entries that explain the issue. Only the checks use this: no request to Claude holds it."""
    explains = {text for _, _, text in _KEY[issue]}
    return {e["entry"] for e in CASE_FILES[issue] if e["text"] in explains}
