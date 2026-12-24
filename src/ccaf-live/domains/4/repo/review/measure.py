"""
Measured on work people did again: how often right, from which
confidence on, and is it still so?

No Claude is needed here.
  share()     counts
  limits()    turns the counts into a rule per kind and field
  to_check()  applies it to one record
  alarms()    watches the samples a person goes on reading
"""

from __future__ import annotations

from backend.read_again import Rows

Segment = tuple[str, str]  # a kind of document and a field: ("mail", "date")
ENOUGH = 50  # with fewer answers above it, a limit is luck
JUMP, AT_LEAST = 3, 3  # three times the months before, and three wrong ones: a single mistake is no alarm


def share(rows: list[Rows]) -> float:
    """How many of the answers were right."""
    return sum(row.right for row in rows) / sum(row.read for row in rows)


def limit(rows: list[Rows], target: float, enough: int = ENOUGH) -> float | None:
    """The lowest confidence from which on the target is met. None: no confidence is good enough, so a person reads all."""
    for sure in sorted({row.sure for row in rows}):
        above = [row for row in rows if row.sure >= sure]
        if sum(row.read for row in above) >= enough and share(above) >= target:
            return sure
    return None


#   Good practice: measure how often the model's confidence is right on answers a person has checked, per document kind and per field, before letting any value skip review.

#   Bad practice: trusting one overall accuracy figure, or one 0.80 limit everywhere: a rare kind, like scans, can be wrong half the time behind a good average.

# We define limits(): it turns the counts into a rule, the lowest confidence that meets the target for each kind and field, or None (-> dict).
def limits(values: dict[str, dict[str, list[Rows]]], target: float) -> dict[Segment, float | None]:
    # Step 6:

    # For every kind of document and every field in it, limit(rows, target) measures its own limit (the braces are two short for loops that make a dict).
    return {(kind, field): limit(rows, target) for kind, fields in values.items() for field, rows in fields.items()}


def unread(values: dict[str, dict[str, list[Rows]]], rule: dict[Segment, float | None]) -> tuple[int, int]:
    """(values that nobody checks under this rule, how many of them are wrong)"""
    rows = []
    for kind, fields in values.items():
        for field, counts in fields.items():
            for row in counts:
                # rule[kind, field] is the least certainty that goes without a person; None means a person checks them all.
                sure = rule[kind, field]
                if sure is not None and row.sure >= sure:
                    rows.append(row)
    return sum(row.read for row in rows), sum(row.read - row.right for row in rows)


def to_check(kind: str, confidence: dict[str, float | None], rule: dict[Segment, float | None]) -> list[str]:
    """The fields of one record that a person reads: also one without a confidence, and one that nobody has measured."""
    fields = dict.fromkeys([field for _, field in rule] + list(confidence))
    return [f for f in fields if (lowest := rule.get((kind, f))) is None or as_share(confidence.get(f)) < lowest]


def as_share(confidence: object) -> float:
    """A schema can't hold a number between 0 and 1. Null and anything else counts as not sure at all."""
    fits = isinstance(confidence, (int, float)) and not isinstance(confidence, bool) and 0 <= confidence <= 1
    return float(confidence) if fits else 0.0


#   Good practice: keep a person checking a small sample of the values the model now handles alone, and stop automating a field as soon as its errors jump.

#   Bad practice: stopping all checks once a field looks safe: a new supplier, form or model can break it, and the model's confidence stays high while it is wrong.

# We define alarms(): it returns the kinds and fields whose wrong values in the sample a person reads have jumped this month (-> list).
def alarms(samples: dict[Segment, tuple[int, ...]]) -> list[Segment]:
    # Step 7:

    # We keep a segment when its last count, wrong[-1], is at least AT_LEAST (3) and over JUMP (3) times the average of the months before (max() avoids dividing by 0).
    return [segment for segment, wrong in samples.items()
            if wrong[-1] >= AT_LEAST and wrong[-1] > JUMP * sum(wrong[:-1]) / max(len(wrong) - 1, 1)]


def stopped(rule: dict[Segment, float | None], found: list[Segment]) -> dict[Segment, float | None]:
    """The rule without these fields: a person reads all of them until the cause is known."""
    return rule | dict.fromkeys(found)
