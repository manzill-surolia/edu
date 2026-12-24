"""
Work out from checked data how sure Claude must be, per type and field.

review/review_log.csv holds the values people have already checked.
  - Each row: the confidence Claude gave, and whether the value was right.
  - The rows are invented.
"""

from __future__ import annotations

import csv
from pathlib import Path

from extraction.extract import quiet

TARGET = 0.98  # accuracy we want among the values nobody checks
MIN_ROWS = 8   # fewer checked values prove nothing; real projects use hundreds
LOG_FILE = Path(__file__).resolve().parent / "review_log.csv"


def load_log() -> dict[tuple[str, str], list[tuple[float, bool]]]:
    """{(document type, field): [(confidence, was it right?), ...]}"""
    segments: dict = {}
    with open(LOG_FILE, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            checked = (float(row["confidence"]), row["correct"] == "yes")
            segments.setdefault((row["doc_type"], row["field"]), []).append(checked)
    return segments


def accuracy(rows: list[tuple[float, bool]]) -> float:
    return sum(ok for _, ok in rows) / len(rows)


def calibrate(segments: dict, log=quiet) -> dict[tuple[str, str], float | None]:
    # Step 1: Measure accuracy overall, then per document type and field.
    #   Why: the average hides a weak corner; the split shows it.
    log(f"[1] accuracy, all fields together: {accuracy([r for rows in segments.values() for r in rows]):.0%}")
    for (doc_type, field), rows in segments.items():
        log(f"[1]   {doc_type:<8} {field:<16} {accuracy(rows):>4.0%}")

    limits = {segment: threshold(rows) for segment, rows in segments.items()}
    for (doc_type, field), limit in limits.items():
        log(f"[2]   {doc_type:<8} {field:<16} accept from {limit or 'never'}")
    return limits


def threshold(rows: list[tuple[float, bool]]) -> float | None:
    # Step 2: Find the lowest confidence from which values reach the target.
    #   Why: above it, values were right often enough to skip a person.
    #   - Only with enough rows to mean something.
    #   - None: no threshold is good enough; a person checks every one.
    for limit in sorted({confidence for confidence, _ in rows}):
        above = [row for row in rows if row[0] >= limit]
        if len(above) >= MIN_ROWS and accuracy(above) >= TARGET:
            return limit
    return None
