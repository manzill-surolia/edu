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

    # Step 2: Name the field and show the numbers in each error.
    #   Why: "Invalid record, try again" gives Claude nothing new to work with.
    gap = total_gap(record)
    if gap:
        fixable.append(f"total: lines + tax = {record['total'] - gap:.2f}, but total is {record['total']:.2f}")
    for amount in unprinted_amounts(record, document):
        fixable.append(f"amount {amount:.2f} is not in the document")
    for name in ("issue_date", "due_date"):
        if record[name] is not None and not is_date(record[name]):  # null is allowed
            fixable.append(f"{name}: {record[name]!r} is not a YYYY-MM-DD date")

    # Step 3: Check whether the document mentions a missing value at all.
    #   Why: if it doesn't, no retry will find it.
    #   - An invoice needs a PO number, and every record a total.
    #   - Mentioned but null: Claude may have missed it, so retry.
    if record["po_number"] is None and record["doc_type"] == "invoice":
        if re.search(r"\bPO\b(?!\s*box)|purchase order", document, re.I):
            fixable.append("po_number: null, but the document mentions a purchase order")
        else:
            missing.append("po_number: null, and the document mentions none")
    if record["total"] is None and re.search(r"\btotal\b", document, re.I):
        fixable.append("total: null, but the document prints a total")
    elif gap is None:
        missing.append("total: an amount is null, so nothing can be added up")
    return fixable, missing
