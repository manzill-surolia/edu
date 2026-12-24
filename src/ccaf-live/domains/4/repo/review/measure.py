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


def limits(values: dict[str, dict[str, list[Rows]]], target: float) -> dict[Segment, float | None]:
    # Step 6: Set a limit per kind of document and per field, not one average.
    #   Why: an average hides a kind that comes in seldom.
    #   - 60 bad scans hardly move the figure for 1,000 invoices.
    #   - 0.80 isn't the same promise everywhere: it is Claude's own guess.
    #   - Only answers a person has read show what it is worth.
    return {(kind, field): limit(rows, target) for kind, fields in values.items() for field, rows in fields.items()}


def unread(values: dict[str, dict[str, list[Rows]]], rule: dict[Segment, float | None]) -> tuple[int, int]:
    """(values that nobody checks under this rule, how many of them are wrong)"""
    rows = [row for kind, fields in values.items() for field, counts in fields.items() for row in counts
            if (sure := rule[kind, field]) is not None and row.sure >= sure]
    return sum(row.read for row in rows), sum(row.read - row.right for row in rows)


def to_check(kind: str, confidence: dict[str, float | None], rule: dict[Segment, float | None]) -> list[str]:
    """The fields of one record that a person reads: also one without a confidence, and one that nobody has measured."""
    fields = dict.fromkeys([field for _, field in rule] + list(confidence))
    return [f for f in fields if (lowest := rule.get((kind, f))) is None or as_share(confidence.get(f)) < lowest]


def as_share(confidence: object) -> float:
    """A schema can't hold a number between 0 and 1. Null and anything else counts as not sure at all."""
    fits = isinstance(confidence, (int, float)) and not isinstance(confidence, bool) and 0 <= confidence <= 1
    return float(confidence) if fits else 0.0


def alarms(samples: dict[Segment, tuple[int, ...]]) -> list[Segment]:
    # Step 7: Keep reading a sample of the values nobody has to check.
    #   Why: a field right for months can go wrong in one.
    #   - A new supplier, a new form, another model.
    #   - Confidence doesn't show it: these were the sure ones.
    #   - The field stops being automatic first; then look for the cause.
    return [segment for segment, wrong in samples.items()
            if wrong[-1] >= AT_LEAST and wrong[-1] > JUMP * sum(wrong[:-1]) / max(len(wrong) - 1, 1)]


def stopped(rule: dict[Segment, float | None], found: list[Segment]) -> dict[Segment, float | None]:
    """The rule without these fields: a person reads all of them until the cause is known."""
    return rule | dict.fromkeys(found)
