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


# We define validate(): it gives two lists (-> tuple[list[str], list[str]]): errors a second look may fix, and gaps it can't.
def validate(record: dict, document: str) -> tuple[list[str], list[str]]:
    # We start both lists empty.
    fixable, missing = [], []

    #   Good practice: check in code what a schema can't (sums, amounts, dates), and make each error name the field and the numbers, so the model knows what to fix.

    #   Bad practice: a vague retry such as "invalid, try again": the model can't tell which field is wrong, so it may repeat the mistake or change a value that was right.

    # Step 2:

    # total_gap(record) gives the printed total minus (lines + tax), or None when an amount is missing.
    gap = total_gap(record)

    # If the gap is not 0 (nor None), the sum is off: the error names what lines + tax add up to and the printed total, with two decimals (:.2f).
    if gap:
        fixable.append(f"total: lines + tax = {record['total'] - gap:.2f}, but total is {record['total']:.2f}")

    # unprinted_amounts(record, document) finds amounts the document never prints, so a number changed to make the sum work is caught too.
    for amount in unprinted_amounts(record, document):
        fixable.append(f"amount {amount:.2f} is not in the document")

    # We check the two dates, issue_date and due_date.
    for name in ("issue_date", "due_date"):
        # A date must be YYYY-MM-DD, which is_date(value) checks; null is allowed, because a document may give no date (`!r` prints the value with its quotes).
        if record[name] is not None and not is_date(record[name]):
            fixable.append(f"{name}: {record[name]!r} is not a YYYY-MM-DD date")

    #   Good practice: check whether the source holds a missing value before you retry; if it doesn't, send the gap to a person, not back to the model.

    #   Bad practice: retrying for a value the document never prints: each retry costs a call and can't find it, and the model may fill the gap with a value that looks real.

    # Step 3:

    # An invoice with no po_number: we look in the document for a purchase order before we ask again.
    if record["po_number"] is None and record["doc_type"] == "invoice":
        # If the document mentions a PO (but not a "PO box") or a purchase order, in any case (re.I), the null is a misread a retry may fix.
        if re.search(r"\bPO\b(?!\s*box)|purchase order", document, re.I):
            fixable.append("po_number: null, but the document mentions a purchase order")
        else:
            # Otherwise the document has none, so it is a gap only a person can fill.
            missing.append("po_number: null, and the document mentions none")

    # A null total in a document that prints the word total (re.search, any case) is a misread a retry may fix.
    if record["total"] is None and re.search(r"\btotal\b", document, re.I):
        fixable.append("total: null, but the document prints a total")
    elif gap is None:
        # Any other null amount means nothing can be added up, and only a person can fill it.
        missing.append("total: an amount is null, so nothing can be added up")

    # We return both lists.
    return fixable, missing
