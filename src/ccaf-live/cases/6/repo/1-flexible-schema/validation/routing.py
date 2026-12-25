"""
Where a claim goes next: on, on with a note, or to a person.

A valid claim is never rejected.
  - The route follows from the record after the checks,
    not from Claude's word alone.
  - A gap is a reason to ask somebody, not to send the claim back.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from schemas.claim_tool import FLEXIBLE_TOOL, schema_errors
from validation.dates import printed, settle

PROCESS, NOTE, REVIEW = "process", "process with a note", "human review"
COPIED = ("claimId", "currencyCode", "policyNumber")  # must be in the form, exactly like this; claimDateRaw: see dates.py
MONEY = re.compile(r"\d[\d,]*\.\d{2}(?!\d)")  # 1,250.00


@dataclass
class Routed:
    """One claim after the checks: the record that is kept, where it goes, and why."""
    record: dict | None
    route: str
    reasons: list[str] = field(default_factory=list)
    dropped: str | None = None  # the ISO date Claude gave, when the checks didn't keep it


def made_up(record: dict, form: str) -> list[str]:
    """Values that are not in the form. claimId can't be null, so a form without one would invite an invented id."""
    found = [f"{name}: {record[name]!r} is not printed in the form" for name in COPIED
             if record[name] is not None and not printed(record[name], form)]
    amounts = {float(text.replace(",", "")) for text in MONEY.findall(form)}
    if record["claimAmount"] is not None and record["claimAmount"] not in amounts:
        found.append(f"claimAmount: {record['claimAmount']} is not printed in the form")
    return found


# route(): checks one flexible record against its form and says where the claim goes: on, on with a note, or to a person.
#   def route(...)  makes a function with this name; run_flexible() in
#                   extraction/extract.py calls it for every record
#   record: dict    input: the record from the model's tool call, with
#                   "claimId": "CLM-3001", "claimDateRaw": "Jan 15, 2024"
#   form: str       input: the claim form's text, with "No.  CLM-3001"
#   -> Routed       returns the record that is kept, its route, the
#                   reasons, and the model's date when it was dropped
def route(record: dict, form: str) -> Routed:
    # schema_errors() checks the record against FLEXIBLE_TOOL's schema (a missing key or a wrong type, which strict should prevent): errors is a list of lines, [] when it passes.
    errors = schema_errors(FLEXIBLE_TOOL, record)

    # With errors, we can't trust the record, so the claim goes to REVIEW without its date; dropped keeps the model's date.
    #   record | {...}   a copy of the record with claimDateNormalized None
    #   errors           the reasons: one line for each refused field
    #   record.get(...)  the model's ISO date, or None when the key is gone
    if errors:
        return Routed(record | {"claimDateNormalized": None}, REVIEW, errors, dropped=record.get("claimDateNormalized"))

    # settle() re-reads the printed date: we get the date that is kept (day) or None and the reason (why).
    #   day, why = ...  fills two names from the pair that settle() returns
    day, why = settle(record, form)

    # We make a copy of the record with dict(), so the changes below don't touch the model's record.
    kept = dict(record)

    # If no date is kept, the copy must say so, with a confidence and a note.
    if day is None:
        # If a date was printed (claimDateRaw isn't empty), the confidence is "unclear".
        if record["claimDateRaw"]:
            # We note "unclear" in confidence.
            confidence = "unclear"
        else:
            # No date was printed at all, so the confidence is None (null).
            confidence = None

        # The copy gets no ISO date, that confidence, and the model's dateNote or else our reason (`|=` merges a dict in).
        #   kept |= {...}                writes these three keys into kept
        #   "claimDateNormalized": None  no ISO date is kept
        #   record["dateNote"] or why    the model's note, else our reason
        kept |= {"claimDateNormalized": None, "dateConfidence": confidence,
                 "dateNote": record["dateNote"] or why}

    #   Good practice: route on what your own checks confirmed, not on the model's word alone, and send a gap to a person with its reason instead of rejecting the item.

    #   Bad practice: rejecting a record because one field is empty, as the rigid schema did: a valid claim with no amount yet is sent back, and nobody asks the customer.

    # Step 6:

    # We start the list of reasons to send the claim to a person; it starts empty.
    reasons = []

    # If the date check gave a reason (why isn't ""), it is the first reason.
    if why:
        reasons.append(why)

    # We add each value that made_up() finds not printed in the form, such as an invented policy number.
    reasons += made_up(record, form)

    # Any reason sends the claim to REVIEW: a person looks at it, and nothing is rejected.
    if reasons:
        # If a date was kept, nothing was dropped.
        if day:
            # We note None in dropped.
            dropped = None
        else:
            # Otherwise dropped is the model's ISO date that the check didn't keep, such as "2024-05-06", so the output can name it.
            dropped = record["claimDateNormalized"]

        # We return the kept record, the route REVIEW, the reasons and the dropped date in a Routed.
        return Routed(kept, REVIEW, reasons, dropped=dropped)

    # We start the list of notes that go with the claim; it starts empty.
    notes = []

    # A date converted with probable confidence, such as "Jan 15, 2024", gets a note naming the printed text.
    if kept["dateConfidence"] == "probable":
        notes.append(f'date converted from "{kept["claimDateRaw"]}"')

    # We go through the two fields a form may leave out: claimAmount and policyNumber.
    for name in ("claimAmount", "policyNumber"):
        # A null one is a question for the customer, not a rejection, so we add a note for it.
        if kept[name] is None:
            notes.append(f"{name} is null: ask the customer")

    # With notes the claim goes on as NOTE: we return it in a Routed with its notes.
    if notes:
        return Routed(kept, NOTE, notes)

    # With no notes the claim is PROCESS and goes on by itself; we return it in a Routed.
    return Routed(kept, PROCESS, notes)
