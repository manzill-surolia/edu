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

# Names for the types below, from the inside out.
# One segment: a document type and a field, ("receipt", "total").
Segment = tuple[str, str]

# One checked value: how sure the model was, and was it right: (0.99, True).
CheckedValue = tuple[float, bool]

# Several checked values, in a list.
CheckedValues = list[CheckedValue]

# Each segment -> its checked values: {("receipt", "total"): [...]}
CheckedBySegment = dict[Segment, CheckedValues]

# Each segment -> its threshold, or None: {("receipt", "total"): 0.96}
Thresholds = dict[Segment, float | None]


def load_log() -> CheckedBySegment:
    """{(document type, field): [(confidence, was it right?), ...]}"""
    segments: dict = {}
    with open(LOG_FILE, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            checked = (float(row["confidence"]), row["correct"] == "yes")
            segments.setdefault((row["doc_type"], row["field"]), []).append(checked)
    return segments


def accuracy(rows: CheckedValues) -> float:
    return sum(ok for _, ok in rows) / len(rows)


#   Good practice: measure the model's accuracy for each document type and field, not only overall, because a good average can hide one weak corner.

#   Bad practice: reporting one overall accuracy, such as 92%: a field that is right only 73% of the time, a receipt's total here, stays hidden.

# calibrate(): measures the accuracy per segment and gives each its threshold.
#   def calibrate(...)  makes a function with this name; main() in
#                       review/routing.py runs it
#   segments: dict      input: each segment -> its checked values, as
#                       load_log() reads them from review_log.csv:
#                       {("receipt", "total"): [(0.99, True), ...]}
#   log=quiet           where the log goes; quiet writes it nowhere
#   -> Thresholds       returns each segment's threshold, or None:
#                       {("receipt", "total"): 0.96, ...}
def calibrate(segments: dict, log=quiet) -> Thresholds:
    # Step 1:

    # We start an empty list, all_checked, for the checked values of every segment together.
    all_checked = []

    # We go through the segments' lists of checked values (segments.values()), one segment at a time.
    for rows in segments.values():
        # We go through that segment's checked values, and append each one to all_checked.
        for row in rows:
            all_checked.append(row)

    # We log the accuracy of all checked values together, "92%"; a good average can hide a weak segment.
    #   accuracy(all_checked)  the share of them that was right: 0.92
    #   :.0%                   prints it as a whole percent: "92%"
    log(f"[1] accuracy, all fields together: {accuracy(all_checked):.0%}")

    # The same for each (document type, field) segment, as load_log() grouped the rows of review_log.csv.
    #   (doc_type, field), rows  takes each item apart into three names:
    #                            "receipt", "total" and its checked values
    #   {doc_type:<8}            the text, padded to 8 characters
    #   {accuracy(rows):>4.0%}   a whole percent, 4 wide: " 73%"
    for (doc_type, field), rows in segments.items():
        log(f"[1]   {doc_type:<8} {field:<16} {accuracy(rows):>4.0%}")

    # threshold(rows) works out each segment's threshold, and we keep them by segment in a dict.
    #   {... for ... in ...}      a short for loop in braces: a dict
    #   segment: threshold(rows)  each segment -> its threshold: 0.96
    limits = {segment: threshold(rows) for segment, rows in segments.items()}

    # We log each segment's threshold: "receipt  total  accept from 0.96".
    #   limit or 'never'  the threshold, or "never" when it is None
    for (doc_type, field), limit in limits.items():
        log(f"[2]   {doc_type:<8} {field:<16} accept from {limit or 'never'}")

    # We return the thresholds.
    return limits


#   Good practice: set each review threshold from values people have checked, per type and field, because the confidence the model states is not a measured probability.

#   Bad practice: picking one threshold such as 0.9 by feel for every field: harder fields need a higher bar, so their wrong values pass without review.

# threshold(): finds the lowest confidence that is safe for one segment.
#   def threshold(...)   makes a function with this name; calibrate()
#                        above runs it
#   rows: CheckedValues  input: one segment's checked values,
#                        [(0.99, True), (0.95, False), ...]
#   -> float | None      returns the lowest confidence from which the
#                        values are right often enough (TARGET) over
#                        enough rows (MIN_ROWS), such as 0.96, or None
#                        when no confidence is
def threshold(rows: CheckedValues) -> float | None:
    # Step 2:

    # We try each confidence in the rows once, from the lowest up.
    #   {... for ... in rows}  makes a set: each confidence once
    #   confidence, _          takes a row apart into two names; "_" is
    #                          the part that we don't use
    #   sorted(...)            the set as a list, the lowest first
    for limit in sorted({confidence for confidence, _ in rows}):
        # We start an empty list, above, for the checked values that the model was at least that sure of.
        above = []

        # We go through the segment's checked values, in their order.
        for row in rows:
            # If its confidence (row[0], its first part) is at or over the limit, we append the row to above.
            if row[0] >= limit:
                above.append(row)

        # Enough rows to mean something (MIN_ROWS), and right often enough (TARGET): this is the threshold, and we stop here.
        if len(above) >= MIN_ROWS and accuracy(above) >= TARGET:
            return limit

    # No confidence is good enough, so a person checks every value of this segment.
    return None
