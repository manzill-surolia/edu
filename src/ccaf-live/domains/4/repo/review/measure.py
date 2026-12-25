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

# Names for the types below, from the inside out.
# A kind of document and a field: ("mail", "date")
Segment = tuple[str, str]

# The counts of one field: a row for each confidence, from 0.9 down to 0.6.
Counts = list[Rows]

# Each field of one kind of document -> its counts: {"date": counts}
FieldCounts = dict[str, Counts]

# Each kind of document -> its fields: {"mail": {"date": counts}}
KindCounts = dict[str, FieldCounts]

# The rule: a kind and field -> its limit, or None: {("mail", "date"): 0.9}
Rule = dict[Segment, float | None]

# How many values of a sample were wrong, month by month: (2, 1, 6)
WrongCounts = tuple[int, ...]

# Each kind and field -> its wrong counts: {("mail", "supplier"): (2, 1, 6)}
Samples = dict[Segment, WrongCounts]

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

# limits(): turns the counts into a rule: a limit for each kind and field.
#   def limits(...)     makes a function with this name
#   values: KindCounts  input: each kind of document -> its fields ->
#                       their counts, {"mail": {"date": [row, row]}}
#   target: float       input: the share that has to be right, 0.98
#   -> Rule             returns the rule: {("mail", "date"): 0.9, ...}
def limits(values: KindCounts, target: float) -> Rule:
    # Step 6:

    # We return a dict with a limit of its own for every kind of document and every field in it (two short for loops in braces).
    #   {key: value for ...}     makes a dict, an entry for each field
    #   (kind, field)            the key: ("mail", "date")
    #   limit(rows, target)      the value: the lowest confidence from
    #                            which on the target is met, or None
    #   for kind, fields in ...  takes each kind with its fields
    #   values.items()           the pairs: "mail" and its fields
    #   for field, rows in ...   then each field with its counts
    #   fields.items()           the pairs: "date" and its rows
    return {(kind, field): limit(rows, target) for kind, fields in values.items() for field, rows in fields.items()}


def unread(values: KindCounts, rule: Rule) -> tuple[int, int]:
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


def to_check(kind: str, confidence: dict[str, float | None], rule: Rule) -> list[str]:
    """The fields of one record that a person reads: also one without a confidence, and one that nobody has measured."""
    fields = dict.fromkeys([field for _, field in rule] + list(confidence))
    return [f for f in fields if (lowest := rule.get((kind, f))) is None or as_share(confidence.get(f)) < lowest]


def as_share(confidence: object) -> float:
    """A schema can't hold a number between 0 and 1. Null and anything else counts as not sure at all."""
    fits = isinstance(confidence, (int, float)) and not isinstance(confidence, bool) and 0 <= confidence <= 1
    return float(confidence) if fits else 0.0


#   Good practice: keep a person checking a small sample of the values the model now handles alone, and stop automating a field as soon as its errors jump.

#   Bad practice: stopping all checks once a field looks safe: a new supplier, form or model can break it, and the model's confidence stays high while it is wrong.

# alarms(): finds the kinds and fields whose errors jumped this month.
#   def alarms(...)   makes a function with this name
#   samples: Samples  input: each kind and field -> how many values of
#                     its sample a person found wrong, month by month
#   -> list[Segment]  returns those that jumped: [("mail", "supplier")]
def alarms(samples: Samples) -> list[Segment]:
    # Step 7:

    # We return the segments whose last month is far above the months before (a short for loop with a test, in brackets).
    #   [segment for ...]          goes into the list: the kind and field
    #   for segment, wrong in ...  takes each pair apart into two names
    #   samples.items()            pairs: ("mail", "supplier") and (2, 1, 6)
    #   if ... and ...             keeps it only when both tests are true
    #   wrong[-1]                  the last month's count: 6
    #   >= AT_LEAST                at least 3 wrong: one mistake is no alarm
    #   wrong[:-1]                 all months but the last: (2, 1)
    #   sum(wrong[:-1])            adds them up: 3
    #   len(wrong) - 1             how many months came before: 2
    #   max(..., 1)                at least 1, so we never divide by 0
    #   JUMP * ... / ...           3 times the average of those months: 4.5
    #   wrong[-1] > ...            6 is above 4.5, so this one is an alarm
    return [segment for segment, wrong in samples.items()
            if wrong[-1] >= AT_LEAST and wrong[-1] > JUMP * sum(wrong[:-1]) / max(len(wrong) - 1, 1)]


def stopped(rule: Rule, found: list[Segment]) -> Rule:
    """The rule without these fields: a person reads all of them until the cause is known."""
    return rule | dict.fromkeys(found)
