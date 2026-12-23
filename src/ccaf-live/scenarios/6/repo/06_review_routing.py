"""
S6.6 · Confidence routing, human review and the hand-off to the ledger
Scenario 6 · Structured Data Extraction

WHAT THE EXAM TESTS
  - Ask for a confidence per field, then set the thresholds from documents people have already checked.
  - Look at accuracy per document type AND field before you automate. A good average can hide one bad corner.
  - Send low-confidence and contradictory records to a person. Keep checking a stratified random sample of the
    accepted ones (some of each type), to catch new kinds of error.

EXAM TRAP
  Trusting the raw number. 0.95 from a model is not "95% right" until you have compared it with checked data.
  And a weak segment needs a HIGHER threshold: more goes to review, not less.

RUN
  python 06_review_routing.py          scripted replies, no key needed
  python 06_review_routing.py --live   real Claude, with the key in your .env file
"""

from __future__ import annotations

import csv
from pathlib import Path

from claude_env import get_client, reply, tool_use
from documents import DOCUMENTS, label
from extractor import FIELDS, as_document, extract, make_tool, obj, total_gap

GATED = ("vendor", "document_number", "total")  # a mistake in one of these pays the wrong person or amount
TARGET = 0.98        # accuracy we want among the values nobody checks
MIN_ROWS = 8         # fewer checked values than this prove nothing. Real projects use hundreds, not 8.
SAMPLE_EVERY = 10    # check 1 in 10 accepted records of each type

CONFIDENCE = obj(**{name: {"type": "number"} for name in GATED}) | {
    "description": "For each field, 0 to 1: how sure you are that the value matches the document."}
TOOL = make_tool("record_document", "Record one purchase document. Use null for anything it doesn't state.",
                 **FIELDS, confidence=CONFIDENCE)


def load_log() -> dict[tuple[str, str], list[tuple[float, bool]]]:
    """review_log.csv: values people have checked. {(doc type, field): [(confidence, was it right?), ...]}"""
    log: dict = {}
    with open(Path(__file__).parent / "review_log.csv", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            log.setdefault((row["doc_type"], row["field"]), []).append((float(row["confidence"]), row["correct"] == "yes"))
    return log


def accuracy(rows: list[tuple[float, bool]]) -> float:
    return sum(ok for _, ok in rows) / len(rows)


def calibrate(log: dict) -> dict[tuple[str, str], float | None]:
    # Step 1: Accuracy for everything together, then per document type and field. The average hides the
    # weak corner; the split shows it.
    print(f"[1] accuracy, all fields together: {accuracy([r for rows in log.values() for r in rows]):.0%}")
    for (doc_type, field), rows in log.items():
        print(f"[1]   {doc_type:<8} {field:<16} {accuracy(rows):>4.0%}")

    # Step 2: Per segment, the lowest threshold at which the values at or above it reach the target, with
    # enough rows to mean something. None means no threshold is good enough: a person checks every one.
    limits = {}
    for segment, rows in log.items():
        good = [t for t, _ in rows if len(above := [r for r in rows if r[0] >= t]) >= MIN_ROWS and accuracy(above) >= TARGET]
        limits[segment] = min(good, default=None)
        print(f"[2]   {segment[0]:<8} {segment[1]:<16} accept from {limits[segment] or 'never'}")
    return limits


def reasons_to_review(record: dict, limits: dict) -> list[str]:
    # Step 4: A person looks when Claude is less sure than this segment's threshold, and also when the record
    # contradicts itself or is unclear. That second check counts however high the confidence is.
    reasons = []
    for field in GATED:
        limit, sure = limits.get((record["doc_type"], field)), record["confidence"][field]
        if record[field] is None:
            reasons.append(f"{field} is null")
        elif limit is None or not limit <= sure <= 1:
            reasons.append(f"{field} {sure} (needs {limit or 'a person'})")
    if record["currency"] == "unclear":
        reasons.append("currency is unclear")
    gap = total_gap(record)
    if gap != 0:
        reasons.append("an amount is null" if gap is None else f"lines and total differ by {abs(gap):.2f}")
    return reasons


class Ledger:
    """The downstream system. The key makes a repeated post harmless."""

    def __init__(self):
        self.entries: dict[tuple, dict] = {}

    def post(self, record: dict) -> str:
        # Step 6: Post under a key made from the document itself. The same invoice emailed twice, or a job
        # that is run again after a crash, then can't be paid twice.
        key = (record["vendor"].lower(), record["document_number"])
        if key in self.entries:
            return "already posted, skipped"
        self.entries[key] = {name: value for name, value in record.items() if name != "confidence"}
        return f"posted {record['total']:.2f} {record['currency']}"


def sure(vendor: float, document_number: float, total: float) -> dict:
    return {"vendor": vendor, "document_number": document_number, "total": total}


# Scripted Claude. The confidence numbers are made up; real ones need the check in steps 1 and 2.
SCRIPT = [reply("tool_use", tool_use(f"t{i}", "record_document", r)) for i, r in enumerate([
    label("KB-2041", confidence=sure(0.99, 0.98, 0.97)),
    label("MC-2198", confidence=sure(0.98, 0.97, 0.98)),
    label("MC-2207", confidence=sure(0.97, 0.96, 0.93)),
    label("OT-530", confidence=sure(0.99, 0.99, 0.97)),
    label("KB-2041", confidence=sure(0.99, 0.98, 0.97)),
], 1)]

if __name__ == "__main__":
    thresholds = calibrate(load_log())
    claude, ledger = get_client(SCRIPT), Ledger()
    accepted: dict[str, int] = {}  # per document type
    review_queue = []

    for doc_id in ("KB-2041", "MC-2198", "MC-2207", "OT-530", "KB-2041-resent"):
        # Step 3: The same extraction as before, plus a confidence for each field that matters. One number for
        # the whole record would not tell the reviewer where to look.
        found = extract(claude, as_document(DOCUMENTS[doc_id]), TOOL)
        print(f"\n[3] {doc_id}: {', '.join(f'{k} {v}' for k, v in found['confidence'].items())}")

        if reasons := reasons_to_review(found, thresholds):
            print(f"[4]   to a person: {'; '.join(reasons)}")
            review_queue.append({"doc_id": doc_id, "reasons": reasons, "record": found, "source": DOCUMENTS[doc_id]})
            continue

        # Step 5: Accepted, but still check some of each document type: stratified random sampling, in exam words.
        # Without it, nobody would notice a new layout going wrong with high confidence. This takes the 1st, 11th,
        # 21st... so the output repeats. In real use pick at random, for example random.random() < 0.1.
        seen = accepted[found["doc_type"]] = accepted.get(found["doc_type"], 0) + 1
        sampled = seen % SAMPLE_EVERY == 1
        print(f"[5]   accepted{f', and sampled for a check (1 in {SAMPLE_EVERY})' if sampled else ''}")
        print(f"[6]   ledger: {ledger.post(found)}")

    print(f"\nin the ledger: {len(ledger.entries)}   waiting for a person: {len(review_queue)}")
    print("Checked records go back into review_log.csv, so the\nthresholds follow what really happens.")
