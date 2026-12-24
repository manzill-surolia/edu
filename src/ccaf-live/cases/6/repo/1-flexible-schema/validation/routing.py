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


def route(record: dict, form: str) -> Routed:
    """Check one flexible record against its form and say where the claim goes."""
    if errors := schema_errors(FLEXIBLE_TOOL, record):  # a missing key or a wrong type: strict should prevent it
        return Routed(record | {"claimDateNormalized": None}, REVIEW, errors, dropped=record.get("claimDateNormalized"))
    day, why = settle(record, form)
    kept = dict(record)
    if day is None:  # what is kept says so: no date, and a reason a person can read
        kept |= {"claimDateNormalized": None, "dateConfidence": "unclear" if record["claimDateRaw"] else None,
                 "dateNote": record["dateNote"] or why}

    # Step 6: Route to human review what the checks can't settle, proceed with annotation when probable, and process the rest.
    #
    #   A claim with a gap is still a valid claim: CLM-1002 has no claim date and CLM-3001 no amount yet, and the answer to a gap is to ask somebody, never to send the claim back as the rigid schema did.
    #
    #   Good practice: route on what your own checks confirmed, not on Claude's word alone, and send a gap to a person with its reason instead of rejecting the item.
    #   Bad practice: rejecting a record because one field is empty, as the rigid schema did: a valid claim with no amount yet is sent back, and nobody asks the customer.
    #
    #   So the route follows from what the checks kept, not from Claude's word alone: route(record, form) returns a Routed with the record, the route and the reasons.
    # The reason from settle(record, form), and any value that made_up(record, form) can't find in the form, send the claim to REVIEW.
    if reasons := [why] * bool(why) + made_up(record, form):
        return Routed(kept, REVIEW, reasons, dropped=None if day else record["claimDateNormalized"])
    # A date converted with probable confidence gets a note naming the printed text, such as "Jan 15, 2024".
    notes = [f'date converted from "{kept["claimDateRaw"]}"'] * (kept["dateConfidence"] == "probable")
    # A null claimAmount or policyNumber is a question for the customer, so it is a note too, not a rejection.
    notes += [f"{name} is null: ask the customer" for name in ("claimAmount", "policyNumber") if kept[name] is None]
    # With notes the claim goes on as NOTE; with none it is PROCESS and goes on by itself.
    return Routed(kept, NOTE if notes else PROCESS, notes)
