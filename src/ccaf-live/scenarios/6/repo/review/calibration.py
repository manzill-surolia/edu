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


#   Good practice: measure the model's accuracy for each document type and field, not only overall, because a good average can hide one weak corner.

#   Bad practice: reporting one overall accuracy, such as 92%: a field that is right only 73% of the time, a receipt's total here, stays hidden.

# We define calibrate(): it logs the accuracy overall and per segment, and gives each segment's threshold (-> dict); segments is {(document type, field): [(confidence, right?), ...]}.
def calibrate(segments: dict, log=quiet) -> dict[tuple[str, str], float | None]:
    # Step 1:

    # We log the accuracy of all checked values together (the brackets are a short for loop that puts every segment's rows in one list; :.0% prints a whole percent).
    log(f"[1] accuracy, all fields together: {accuracy([r for rows in segments.values() for r in rows]):.0%}")

    # The same for each (document type, field) segment, as load_log() grouped the rows of review_log.csv.
    for (doc_type, field), rows in segments.items():
        log(f"[1]   {doc_type:<8} {field:<16} {accuracy(rows):>4.0%}")

    # threshold(rows) works out each segment's threshold, and we keep them by segment (the braces are a short for loop that builds a dict).
    limits = {segment: threshold(rows) for segment, rows in segments.items()}

    # We log each segment's threshold, or "never" when it has none (limit or 'never').
    for (doc_type, field), limit in limits.items():
        log(f"[2]   {doc_type:<8} {field:<16} accept from {limit or 'never'}")

    # We return the thresholds.
    return limits


#   Good practice: set each review threshold from values people have checked, per type and field, because the confidence the model states is not a measured probability.

#   Bad practice: picking one threshold such as 0.9 by feel for every field: harder fields need a higher bar, so their wrong values pass without review.

# We define threshold(): it gives the lowest confidence from which this segment's checked values are right often enough (TARGET) over enough rows (MIN_ROWS), or None when none is (-> float | None).
def threshold(rows: list[tuple[float, bool]]) -> float | None:
    # Step 2:

    # We try each confidence in the rows once, from the lowest up (the braces make a set, which holds each value once; sorted() puts them in order).
    for limit in sorted({confidence for confidence, _ in rows}):
        # above holds the checked values that the model was at least that sure of (the brackets are a short for loop).
        above = [row for row in rows if row[0] >= limit]

        # Enough rows to mean something (MIN_ROWS), and right often enough (TARGET): this is the threshold.
        if len(above) >= MIN_ROWS and accuracy(above) >= TARGET:
            return limit

    # No confidence is good enough, so a person checks every value of this segment.
    return None
