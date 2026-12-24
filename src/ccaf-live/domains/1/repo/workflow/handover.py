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
# Built by write_note(case, said) below. workflow/email_desk.py calls it when Claude calls hand_to_person,
# and when a run ends unfinished.
@dataclass
class HandOver:
    # from the desk's records
    customer: str
    claim: str
    paid_so_far: str
    findings: list[str]
    why_a_person: str
    earlier_emails: str
    # from Claude
    root_cause: str = ""
    recommended: str = ""
    rationale: str = ""


def write_note(case: EmailCase, said: dict | None = None) -> HandOver:
    """The note for one email.

    `said` is the input of hand_to_person.
    Without it (a run that broke off), Claude's three fields stay empty.
    """
    claim, plan, said = store.claim(case.claim_id), case.plan or {}, said or {}
    earlier = accounts.EARLIER_EMAILS.get(case.claim_id, [])
    who = f"{case.customer['name']}, {case.customer['customer_id']}, verified" if case.customer else "NOT VERIFIED"
    # Step 7: Compile structured handoff summaries: who, what, how much and why a person, filled from the records.
    #
    #   The person who takes over can't see this conversation: human agents lack access to the conversation transcript, and can't ask Claude. A free-text note like "Payment looks fine, amount still open. Customer is upset." leaves out who wrote, which claim, how much was paid and why a person has it, as in the third old version.
    #
    #   Good practice: fill a handoff note's facts from the records in code, and let Claude write only the judgement fields, because the person taking over can't see the conversation.
    #   Bad practice: a free-text note written by Claude, as in the third old version: it left out who wrote, which claim, how much was paid and why a person has it.
    #
    #   So the note is a HandOver with fixed fields: code fills them the same way for every email, and Claude only the root cause, the range and the rationale: write_note(case, said) builds it.
    # HandOver(...) gets the customer, the claim, paid_so_far, the findings, why_a_person and earlier_emails from the records.
    note = HandOver(
        customer=f"{who}, wrote from {case.email['from']}",
        claim=f"{claim['claim_id']}, {claim['what']}, invoice ${claim['amount']:,.2f}, {claim['date']}",
        paid_so_far=f"${accounts.paid_before(case.claim_id):,.2f}",
        findings=plan.get("findings") or ["none: the desk got no further"],
        why_a_person=why(case),
        earlier_emails=f"{len(earlier)}, first on {earlier[0]}" if earlier else "none",
        # root_cause and rationale are Claude's, from hand_to_person's input; they can be wrong, so they stand beside the facts.
        root_cause=str(said.get("root_cause") or "").strip(),
        rationale=str(said.get("rationale") or "").strip())
    # The recommended range is Claude's too, written as "$250.00 to $620.00".
    if "recommended_min" in said and "recommended_max" in said:
        note.recommended = f"${said['recommended_min']:,.2f} to ${said['recommended_max']:,.2f}"
    # When Claude hands over, not_ready(case, note, said) then refuses a note with any field left empty.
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
