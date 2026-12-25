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

    # The rule starts as an empty dict: it will get a limit of its own for every kind of document and every field in it.
    rule = {}

    # We go through each kind of document with its fields: values.items() gives the pairs, "mail" and its fields.
    #   for kind, fields in ...  takes each pair apart into two names
    for kind, fields in values.items():
        # Then we go through each field of this kind with its counts: "date" and its rows.
        #   for field, rows in ...  takes each pair apart into two names
        for field, rows in fields.items():
            # Under the key (kind, field), ("mail", "date"), we put what limit(rows, target) gives: the lowest confidence from which on the target is met, or None.
            rule[(kind, field)] = limit(rows, target)

    # We return the rule: {("mail", "date"): 0.9, ...}.
    return rule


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

    # jumped starts as an empty list: it will get each kind and field whose errors jumped.
    jumped = []

    # We go through each kind and field with its wrong counts: samples.items() gives the pairs, ("mail", "supplier") and (2, 1, 6).
    #   for segment, wrong in ...  takes each pair apart into two names
    for segment, wrong in samples.items():
        # wrong[-1] is the last month's count: 6.
        last_month = wrong[-1]

        # If the last month has fewer than AT_LEAST (3) wrong values, we go on with the next segment (continue): a single mistake is no alarm.
        if last_month < AT_LEAST:
            continue

        # sum() adds up the counts of all months but the last (wrong[:-1], the slice (2, 1)): 3.
        before = sum(wrong[:-1])

        # We count the months before the last one, and max() makes it at least 1, so we never divide by 0: 2.
        #   len(wrong) - 1  how many months came before the last: 2
        #   max(..., 1)     at least 1: a sample of one month gives 1
        months_before = max(len(wrong) - 1, 1)

        # If the last month is above JUMP (3) times the average of the months before (3 * 3 / 2 = 4.5), we append the segment to jumped: 6 is above 4.5, so it is an alarm.
        if last_month > JUMP * before / months_before:
            jumped.append(segment)

    # We return the kinds and fields that jumped: [("mail", "supplier")].
    return jumped


def stopped(rule: Rule, found: list[Segment]) -> Rule:
    """The rule without these fields: a person reads all of them until the cause is known."""
    return rule | dict.fromkeys(found)
