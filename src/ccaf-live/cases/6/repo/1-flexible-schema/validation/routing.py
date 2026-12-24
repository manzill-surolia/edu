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


# We define route(): it checks one flexible record against its form and returns a Routed (-> Routed) that says where the claim goes.
def route(record: dict, form: str) -> Routed:
    # schema_errors() checks the record against FLEXIBLE_TOOL's schema (a missing key or a wrong type, which strict should prevent); with errors, the claim goes to REVIEW without its date.
    if errors := schema_errors(FLEXIBLE_TOOL, record):
        return Routed(record | {"claimDateNormalized": None}, REVIEW, errors, dropped=record.get("claimDateNormalized"))

    # settle() re-reads the printed date: we get the date that is kept (day) or None and the reason (why).
    day, why = settle(record, form)

    # We make a copy of the record with dict(), so the changes below don't touch the model's record.
    kept = dict(record)

    # If no date is kept, the copy says so: no ISO date, "unclear" when a date was printed (null when none), and the model's dateNote or else our reason (`|=` merges a dict in).
    if day is None:
        kept |= {"claimDateNormalized": None, "dateConfidence": "unclear" if record["claimDateRaw"] else None,
                 "dateNote": record["dateNote"] or why}

    #   Good practice: route on what your own checks confirmed, not on the model's word alone, and send a gap to a person with its reason instead of rejecting the item.

    #   Bad practice: rejecting a record because one field is empty, as the rigid schema did: a valid claim with no amount yet is sent back, and nobody asks the customer.

    # Step 6:

    # The reasons: the date's reason, if any (`[why] * bool(why)` is [] when why is ""), plus each value made_up() finds not printed in the form; any reason sends the claim to REVIEW.
    if reasons := [why] * bool(why) + made_up(record, form):
        return Routed(kept, REVIEW, reasons, dropped=None if day else record["claimDateNormalized"])

    # A date converted with probable confidence gets a note naming the printed text, such as "Jan 15, 2024" (the list is empty when it isn't probable).
    notes = [f'date converted from "{kept["claimDateRaw"]}"'] * (kept["dateConfidence"] == "probable")

    # A null claimAmount or policyNumber is a question for the customer, so we add a note for each, not a rejection (the brackets are a short for loop).
    notes += [f"{name} is null: ask the customer" for name in ("claimAmount", "policyNumber") if kept[name] is None]

    # With notes the claim goes on as NOTE; with none it is PROCESS and goes on by itself; we return it in a Routed.
    return Routed(kept, NOTE if notes else PROCESS, notes)
