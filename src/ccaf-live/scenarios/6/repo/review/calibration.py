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
    # Step 1: Analyze accuracy by document type and field, to verify consistent performance across all segments.
    #
    #   A system that maintains high accuracy overall can still be poor in one corner. In review/review_log.csv all checked values together are right 92% of the time, but a receipt's total only 73%: the average hides that weak corner, and the split shows it.
    #
    #   Good practice: measure Claude's accuracy for each document type and field, not only overall, because a good average can hide one weak corner.
    #   Bad practice: reporting one overall accuracy, such as 92%: a field that is right only 73% of the time, a receipt's total here, stays hidden.
    #
    #   So the program prints the accuracy of all checked values at once, then of each document type and field: calibrate(segments, log) does it with accuracy(rows), on the segments load_log() reads.
    # accuracy(rows) over every checked value at once: the one number that can look fine.
    log(f"[1] accuracy, all fields together: {accuracy([r for rows in segments.values() for r in rows]):.0%}")
    # The same for each (document type, field) segment, as load_log() grouped the rows of review_log.csv.
    for (doc_type, field), rows in segments.items():
        log(f"[1]   {doc_type:<8} {field:<16} {accuracy(rows):>4.0%}")

    limits = {segment: threshold(rows) for segment, rows in segments.items()}
    for (doc_type, field), limit in limits.items():
        log(f"[2]   {doc_type:<8} {field:<16} accept from {limit or 'never'}")
    return limits


def threshold(rows: list[tuple[float, bool]]) -> float | None:
    # Step 2: Calibrate review thresholds using labeled validation sets: the lowest confidence that reaches the target.
    #
    #   Claude says how sure it is of each field, but a 0.9 from Claude doesn't mean right 9 times in 10. The values people already checked show what it does mean: a receipt's total was right often enough only from 0.96 up, an invoice's document number from 0.82.
    #
    #   Good practice: set each review threshold from values people have checked, per type and field, because the confidence Claude states is not a measured probability.
    #   Bad practice: picking one threshold such as 0.9 by feel for every field: harder fields need a higher bar, so their wrong values pass without review.
    #
    #   So for each segment we look for the lowest confidence from which at least MIN_ROWS (8) checked values are right at least TARGET (98%) of the time, or None: threshold(rows) finds it.
    # Each confidence that occurs in the rows, lowest first, is tried as the threshold.
    for limit in sorted({confidence for confidence, _ in rows}):
        # above holds the checked values that Claude was at least that sure of.
        above = [row for row in rows if row[0] >= limit]
        # Enough rows to mean something (MIN_ROWS), and right often enough (TARGET): this is the threshold.
        if len(above) >= MIN_ROWS and accuracy(above) >= TARGET:
            return limit
    # No confidence is good enough, so a person checks every value of this segment.
    return None
