"""
The checks: sums, amounts and dates, and whether a gap can be filled.

A strict schema makes sure that total is a number.
  - Only code like this can see that it is the wrong number.
"""

from __future__ import annotations

import re
from datetime import date


def total_gap(record: dict) -> float | None:
    """Printed total minus (lines + tax). Anything but 0 means a misread, or a mistake in the document.
    None when an amount is missing, so there is nothing to add up."""
    amounts = [line["amount"] for line in record["lines"]] + [record["total"]]
    if None in amounts:
        return None
    return round(record["total"] - sum(amounts[:-1]) - (record["tax"] or 0), 2)


def unprinted_amounts(record: dict, document: str) -> list[float]:
    """Amounts that were misread, or changed to make the sum work. A line may also be quantity x unit price,
    because an email can say "three cleans at 85" and never print 255."""
    printed = {float(n) for n in re.findall(r"\d+(?:\.\d+)?", document.replace(",", ""))}
    allowed = [(record["tax"], printed), (record["total"], printed)]
    for line in record["lines"]:
        price = line["unit_price"] if line["unit_price"] in printed else 0  # an invented price proves nothing
        allowed.append((line["amount"], printed | {round((line["quantity"] or 0) * price, 2)}))
    return [amount for amount, known in allowed if amount and abs(amount) not in known]


def is_date(value: str) -> bool:
    try:
        return date.fromisoformat(value).isoformat() == value  # newer Pythons also read 20261212
    except ValueError:
        return False


def validate(record: dict, document: str) -> tuple[list[str], list[str]]:
    """Two lists: errors a second look may fix, and gaps it can't."""
    fixable, missing = [], []

    # Step 2: Check what a schema can't, and write specific validation errors: the field and the numbers.
    #
    #   Here the system validates the output for what the schema can't see. "Invalid record, try again" gives Claude nothing new to work with, but "total: lines + tax = 108.00, but total is 90.00" tells it exactly which field to look at, and why.
    #
    #   Good practice: check in code what a schema can't (sums, amounts, dates), and make each error name the field and the numbers, so Claude knows what to fix.
    #   Bad practice: a vague retry such as "invalid, try again": Claude can't tell which field is wrong, so it may repeat the mistake or change a value that was right.
    #
    #   So each error names the field or amount that is wrong and shows the numbers, and goes into fixable, the list a retry may fix: validate(record, document) runs these checks.
    # total_gap(record) is the printed total minus the lines and tax: anything but 0 means a misread, or a mistake in the document.
    gap = total_gap(record)
    if gap:
        fixable.append(f"total: lines + tax = {record['total'] - gap:.2f}, but total is {record['total']:.2f}")
    # unprinted_amounts(record, document) finds amounts the document never prints, so a number changed to make the sum work is caught too.
    for amount in unprinted_amounts(record, document):
        fixable.append(f"amount {amount:.2f} is not in the document")
    # A date must be YYYY-MM-DD, which is_date(value) checks; null is allowed, because a document may give no date.
    for name in ("issue_date", "due_date"):
        if record[name] is not None and not is_date(record[name]):
            fixable.append(f"{name}: {record[name]!r} is not a YYYY-MM-DD date")

    # Step 3: Check whether the information is simply absent from the source document, where retries are ineffective.
    #
    #   Greyfriars Stationery's invoice GS-77 was "Ordered by phone" and prints no purchase order number anywhere. Asking Claude again can't find what isn't there, and pressing it might make one up. But if a document says "PO 7802" and the record has null, Claude just missed it, and a retry can help.
    #
    #   Good practice: check whether the source holds a missing value before you retry; if it doesn't, send the gap to a person, not back to Claude.
    #   Bad practice: retrying for a value the document never prints: each retry costs a call and can't find it, and Claude may fill the gap with a value that looks real.
    #
    #   So a missing value goes into fixable when the document mentions it, and into missing when it doesn't: validate(record, document) returns both lists.
    # An invoice needs a PO number: if the document mentions a PO or a purchase order, Claude missed it (fixable); if not, a person fills the gap (missing).
    if record["po_number"] is None and record["doc_type"] == "invoice":
        if re.search(r"\bPO\b(?!\s*box)|purchase order", document, re.I):
            fixable.append("po_number: null, but the document mentions a purchase order")
        else:
            missing.append("po_number: null, and the document mentions none")
    # A null total in a document that prints a total is a misread; any other null amount means nothing can be added up, and only a person can fill it.
    if record["total"] is None and re.search(r"\btotal\b", document, re.I):
        fixable.append("total: null, but the document prints a total")
    elif gap is None:
        missing.append("total: an amount is null, so nothing can be added up")
    return fixable, missing
