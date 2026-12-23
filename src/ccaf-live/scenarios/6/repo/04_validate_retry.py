"""
S6.4 · Validate and retry, and know when a retry can't help
Scenario 6 · Structured Data Extraction

WHAT THE EXAM TESTS
  - A strict schema stops malformed records. It can't see that the lines don't add up or a date is impossible:
    your code checks that.
  - The retry request holds the document, the failed record and the exact errors.
  - A retry fixes misread values and wrong formats. It can't fix information that is not in the document.

EXAM TRAP
  Retrying a missing value. Asking again for a PO number the document never had either fails again or
  pushes the model to make one up.

ALSO KNOW
  The exam guide has the model output calculated_total next to stated_total, plus a conflict_detected flag.
  Here code does the sum: it is exact, and it can't be talked round. Many teams write such checks in Pydantic.

RUN
  python 04_validate_retry.py          scripted replies, no key needed
  python 04_validate_retry.py --live   real Claude, with the key in your .env file
"""

from __future__ import annotations

import json
import re
from datetime import date

from claude_env import get_client, reply, tool_use
from documents import DOCUMENTS, label
from extractor import as_document, extract, total_gap

MAX_RETRIES = 2


def unprinted_amounts(record: dict, document: str) -> list[float]:
    """Amounts that were misread, or changed to make the sum work. A line may also be quantity x unit price,
    because an email can say "three cleans at 85" and never print 255."""
    printed = {float(n) for n in re.findall(r"\d+(?:\.\d+)?", document.replace(",", ""))}
    allowed = [(record["tax"], printed), (record["total"], printed)]
    for line in record["lines"]:
        product = round((line["quantity"] or 0) * (line["unit_price"] or 0), 2)
        allowed.append((line["amount"], printed | {product}))
    return [amount for amount, known in allowed if amount and abs(amount) not in known]


def validate(record: dict, document: str) -> tuple[list[str], list[str]]:
    """Two lists: errors a second look may fix, and gaps it can't."""
    # Step 2: Each message names the field and shows the numbers. "Invalid record, try again" would give
    # Claude nothing new to work with.
    fixable, missing = [], []
    gap = total_gap(record)
    if gap:
        fixable.append(f"total: lines + tax = {record['total'] - gap:.2f}, but total is {record['total']:.2f}")
    for amount in unprinted_amounts(record, document):
        fixable.append(f"amount {amount:.2f} is not in the document")
    for name in ("issue_date", "due_date"):
        value = record[name] or "2026-01-01"  # null is allowed
        try:
            if date.fromisoformat(value).isoformat() != value:  # newer Pythons also read 20261212
                raise ValueError
        except ValueError:
            fixable.append(f"{name}: {value!r} is not a YYYY-MM-DD date")

    # Step 3: The ledger needs a PO number and a total. If the record has null, ask: does the document mention
    # one at all? If it does, Claude may have missed it. If it doesn't, no retry will find it.
    if record["po_number"] is None:
        mentioned = re.search(r"\bPO\b|purchase order", document, re.I)
        if mentioned:
            fixable.append("po_number: null, but the document mentions a purchase order")
        else:
            missing.append("po_number: null, and the document mentions none")
    if record["total"] is None and re.search(r"\btotal\b", document, re.I):
        fixable.append("total: null, but the document prints a total")
    elif gap is None:
        missing.append("total: an amount is null, so nothing can be added up")
    return fixable, missing


def retry_prompt(document: str, record: dict, errors: list[str]) -> str:
    # Step 4: Send all three: the document to read again, the record that failed, and what is wrong with it.
    # The last sentence matters: without it, Claude might change a number just to make the sum work. A prompt
    # can't rule that out, so validate() also looks for every amount in the document.
    return (f"{as_document(document)}\n\nAn earlier record failed our checks.\n"
            f"<failed_record>{json.dumps(record)}</failed_record>\n"
            "<errors>\n" + "\n".join(errors) + "\n</errors>\n"
            "Read the document again and correct what was misread. If the document really says this, keep it as it is.")


def process(client, doc_id: str) -> str:
    document = DOCUMENTS[doc_id]
    # Step 1: The first extraction is an ordinary one. The record fits the schema, which says nothing yet
    # about whether it is right.
    record = extract(client, as_document(document))
    print(f"\n[1] {doc_id}: total {record['total']}, PO {record['po_number']}")

    retries, last_errors = 0, []
    while True:
        fixable, missing = validate(record, document)
        for error in fixable:
            print(f"[2]   {error}")
        for gap in missing:
            print(f"[3]   {gap}")

        # Step 5: Three ways out: nothing left to fix, the same errors twice, or the retry limit. The same errors
        # twice usually mean Claude read it correctly and the document itself is wrong, so a person decides.
        if not fixable:
            outcome = "a person fills the gap" if missing else ("fixed by retry" if retries else "right first time")
            break
        if fixable == last_errors:
            outcome = "same errors twice: check with the supplier"
            break
        if retries == MAX_RETRIES:
            outcome = "still failing"
            break
        retries, last_errors = retries + 1, fixable
        print(f"[4]   retry {retries}: document + failed record + errors")
        record = extract(client, retry_prompt(document, record, fixable))
    print(f"[5]   {outcome} (retries: {retries})")
    return outcome


# Scripted Claude. FP-118: takes the goods total first, then corrects it. OT-530: the invoice's own sum is wrong,
# so an honest second reading gives the same numbers.
SCRIPT = [reply("tool_use", tool_use(f"t{i}", "record_document", r)) for i, r in enumerate([
    label("KB-2041"),
    label("FP-118", total=90.0), label("FP-118"),
    label("GS-77"),
    label("OT-530"), label("OT-530"),
], 1)]

if __name__ == "__main__":
    claude = get_client(SCRIPT)
    outcomes = {doc_id: process(claude, doc_id) for doc_id in ("KB-2041", "FP-118", "GS-77", "OT-530")}
    to_person = [d for d, o in outcomes.items() if o not in ("right first time", "fixed by retry")]
    print(f"\nready for the ledger: {len(outcomes) - len(to_person)}   for a person: {', '.join(to_person) or 'none'}")
