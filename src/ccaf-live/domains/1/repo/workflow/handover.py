"""
The hand-over note: fixed fields for a person outside the conversation.

Code fills every field it knows from the records.
  - Claude fills the three that need judgement.
  - Free text could leave out the amount or the reason.
  - Here a missing field has a name; the note goes back until it is there.
It is the desk's protocol for mid-process escalation: customer details,
root cause analysis and recommended actions, each in a field of its own.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from backend import accounts, store
from workflow.concerns import EmailCase


FROM_CLAUDE = ("root_cause", "recommended", "rationale")  # the other fields come from the desk's records


# The fixed fields of the note a person gets when the desk hands an email over mid-process.
# Built by write_note(case, said) below. workflow/email_desk.py calls it when the model calls hand_to_person,
# and when a run ends unfinished.
#   @dataclass            turns the names below into the note's fields
#   class HandOver        makes a type with this name: a note is a HandOver
#   customer: str         a field that must be given, a text
#   findings: list[str]   a field that holds a list of texts
#   root_cause: str = ""  a field that starts as "", an empty text
@dataclass
class HandOver:
    # from the desk's records
    customer: str
    claim: str
    paid_so_far: str
    findings: list[str]
    why_a_person: str
    earlier_emails: str
    # from the model
    root_cause: str = ""
    recommended: str = ""
    rationale: str = ""


# write_note(): builds the hand-over note for one email.
#   def write_note(...)       makes a function with this name
#   case: EmailCase           input: the record of this email
#   said: dict | None = None  input: what the model gave hand_to_person;
#                             None when a run broke off: the model's
#                             three fields stay empty then
#   -> HandOver               returns the note, a HandOver object
def write_note(case: EmailCase, said: dict | None = None) -> HandOver:
    # We read the claim's record from the store with store.claim(case.claim_id).
    claim = store.claim(case.claim_id)

    # We take the email's plan, or an empty dict when there is no plan yet (`or` gives the value behind it when case.plan is None).
    plan = case.plan or {}

    # We keep what the model said, or an empty dict when said is None, because a run that broke off has nothing from the model.
    said = said or {}

    # The days of the customer's earlier emails about this claim.
    #   accounts.EARLIER_EMAILS  a dict: claim number -> list of days
    #   .get(case.claim_id, [])  the list for this claim; an empty
    #                            list when there is none
    earlier = accounts.EARLIER_EMAILS.get(case.claim_id, [])

    # If the sender was verified, the note says who it is, from the check: "Nora Weiss, C-16, verified".
    if case.customer:
        who = f"{case.customer['name']}, {case.customer['customer_id']}, verified"
    else:
        # Else the note gives no name, only "NOT VERIFIED": a name nobody checked must not reach the person as a fact.
        who = "NOT VERIFIED"

    #   Good practice: fill a handoff note's facts from the records in code, and let the model write only the judgement fields, because the person taking over can't see the conversation.

    #   Bad practice: a free-text note written by the model, as in the third old version: it left out who wrote, which claim, how much was paid and why a person has it.

    # Step 7:

    # If the customer wrote before about this claim, the note says how many times and the first day.
    #   len(earlier)  how many earlier emails there are: 2
    #   earlier[0]    the first day on the list
    if earlier:
        earlier_text = f"{len(earlier)}, first on {earlier[0]}"
    else:
        # Else the note says "none".
        earlier_text = "none"

    # We take the model's root cause from hand_to_person's input, or "" when it gave none.
    #   said.get("root_cause")  the model's text; None without one
    #   or ""                   an empty text in place of None
    root_cause_said = said.get("root_cause") or ""

    # We make it a text with str() and cut the spaces at its ends with .strip(), because the model may send any value.
    root_cause = str(root_cause_said).strip()

    # We take the model's rationale the same way, or "" when it gave none.
    rationale_said = said.get("rationale") or ""

    # We make it a text with str() and cut the spaces at its ends with .strip().
    rationale = str(rationale_said).strip()

    # We fill the HandOver's facts in code from the records; root_cause and rationale are the model's, from hand_to_person's input: they can be wrong, so they stand beside the facts.
    #   HandOver(customer=..., ...)    makes the note, field by field
    #   f"{who}, wrote from ..."       who it is, and the email's address
    #   claim=f"..."                   number, what happened, invoice, day
    #   {claim['amount']:,.2f}         with cents: 750.00; comma from 1,000
    #   accounts.paid_before(...)      the dollars paid on the claim so far
    #   plan.get("findings") or [...]  the plan's findings; without a plan,
    #                                  one line that says there are none
    #   why(case)                      the reason why a person has it
    note = HandOver(
        customer=f"{who}, wrote from {case.email['from']}",
        claim=f"{claim['claim_id']}, {claim['what']}, invoice ${claim['amount']:,.2f}, {claim['date']}",
        paid_so_far=f"${accounts.paid_before(case.claim_id):,.2f}",
        findings=plan.get("findings") or ["none: the desk got no further"],
        why_a_person=why(case),
        earlier_emails=earlier_text,
        root_cause=root_cause,
        rationale=rationale)

    # If the model gave both ends of a range, we write the recommended range, which is the model's too, as "$250.00 to $620.00".
    #   "recommended_min" in said       true when said has this key
    #   and                             both keys must be there
    #   {said['recommended_min']:,.2f}  the low end with cents: 250.00
    if "recommended_min" in said and "recommended_max" in said:
        note.recommended = f"${said['recommended_min']:,.2f} to ${said['recommended_max']:,.2f}"

    # We return the note; when the model hands over, not_ready(case, note, said) then refuses a note with any field left empty.
    return note


def why(case: EmailCase) -> str:
    if case.checked and not case.customer:
        return f"the sender is not verified: {case.not_verified}"
    return (case.plan or {}).get("why_a_person") or "the agent asks for a person"


def not_ready(case: EmailCase, note: HandOver, said: dict) -> str:
    """What is wrong with the note, or '' when a person can decide from it."""
    if empty := [name for name, value in asdict(note).items() if not value]:
        return f"The note has no {', '.join(empty)}. The person can't ask you, so fill in every field."
    low, high, most = said["recommended_min"], said["recommended_max"], (case.plan or {}).get("total", 0)
    if not 0 <= low <= high <= most:
        return f"The recommended range must run from low to high, between $0.00 and the plan's ${most:,.2f}."
    return ""


def as_text(note: dict) -> str:
    """The note as the person reads it: one line per field, and one per finding."""
    lines = []
    for name, value in note.items():
        lines.append(f"{name.replace('_', ' ')}: " + ("" if isinstance(value, list) else value or "MISSING"))
        lines += [f"  {n}. {item}" for n, item in enumerate(value, 1)] if isinstance(value, list) else []
    return "\n".join(line.rstrip() for line in lines)
