"""
What Oakrow's desks have done, held in memory: comments on pull requests, the pay list, receipts, and work for a person.

A run is judged by what is in here, not by what Claude says about it. Every program of this project calls reset()
first, so each run and each test begins the same.
"""

from __future__ import annotations

from backend.invoices import FIELDS

COMMENTS: dict[str, list[dict]] = {}  # pull request -> the findings posted on it; [] means reviewed, nothing to say
PAY_LIST: list[dict] = []  # the records of the invoices to pay, each invoice once
RECEIPTS: list[dict] = []  # what a shop has paid already: for the books, never for the pay list
HANDOVERS: list[dict] = []  # work that no desk could finish, with the reason
CHECKS: list[dict] = []  # what the checks found in the first answers, and if a retry repaired it


def reset() -> None:
    """Back to an empty desk."""
    COMMENTS.clear()
    PAY_LIST.clear()
    RECEIPTS.clear()
    HANDOVERS.clear()
    CHECKS.clear()


def post(pr: str, findings: list[dict]) -> None:
    """Post the findings of one review. A new review of the same pull request replaces the one before."""
    COMMENTS[pr] = [dict(f) for f in findings]


def put_on_list(record: dict) -> str:
    """Adds an invoice once, and says what happened. "new": it is on the pay list now. "copy": the same record was there
    already. "differs": three fields agree, or supplier and number do, so it is most likely the same invoice with a wrong
    value. A person looks at that one: one invoice with two records would be paid twice."""
    alike = [{f for f in FIELDS if as_compared(there[f]) == as_compared(record[f])} for there in PAY_LIST]
    if any(len(same) == len(FIELDS) for same in alike):
        return "copy"
    if any(len(same) == len(FIELDS) - 1 or {"supplier", "invoice_number"} <= same for same in alike):
        return "differs"
    PAY_LIST.append(dict(record))
    return "new"


def as_compared(value: object) -> object:
    """Capitals and spaces don't make another supplier or another number."""
    return " ".join(value.split()).casefold() if isinstance(value, str) else value


def book(receipt: dict) -> None:
    """A receipt goes into the books. If the same one comes in again, its number shows it, and it is not booked twice."""
    if receipt["receipt_number"] is None or receipt not in RECEIPTS:
        RECEIPTS.append(dict(receipt))


def hand_over(what: str, reason: str) -> None:
    """A person takes over. `what` is a pull request or a document."""
    HANDOVERS.append({"what": what, "reason": reason})


def log_check(document: str, pattern: str, field: str, repaired: bool) -> None:
    """One finding of a check. `pattern` is the kind of mistake, always in the same words, so that it can be counted."""
    CHECKS.append({"document": document, "pattern": pattern, "field": field, "repaired": repaired})
