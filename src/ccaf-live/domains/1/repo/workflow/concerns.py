"""
One email, several concerns: the list, a shared record, one plan for all.

An EmailCase is made new for every email.
  - Code fills it from tool results, never from what Claude says of them.
  - The findings are Claude's.
  - The amounts, the check for double work and the limit are code.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from claude_env import MODEL
from loop.agent_loop import words

DESK_LIMIT = 500.00  # dollars this desk pays for one email without a person
LOOK_UPS = {"damage": "read_damage", "payment": "read_payments", "account": "read_account"}  # a concern's kind -> its tool

SPLIT = """List every separate concern in this email to an insurer, in the email's order. Do not answer them. The kinds:
damage: new or remaining damage. payment: a claim was paid wrongly or not in full. account: a booking on the customer's \
account, such as a premium. other: anything else."""
CONCERNS = {"type": "object", "required": ["concerns"], "additionalProperties": False, "properties": {
    "concerns": {"type": "array", "items": {
        "type": "object", "required": ["request", "kind"], "additionalProperties": False, "properties": {
            # The short field comes last: a list can end after its first entry when each entry ends in free text
            "request": {"type": "string", "description": "What the customer says, in a few words"},
            "kind": {"type": "string", "enum": [*LOOK_UPS, "other"]}}}}}}


@dataclass
class EmailCase:
    """What the desk knows about one email. All of its concerns share this one record."""
    email: dict  # from, text
    claim_id: str
    concerns: list[dict] = field(default_factory=list)  # kind and request; the first one is number 1
    checked: bool = False  # verify_customer has answered, one way or the other
    customer: dict | None = None  # who it is, once the answer was verified_status true
    not_verified: str = ""  # else the reason
    looked_up: dict[str, dict] = field(default_factory=dict)  # look-up -> its result
    plan: dict | None = None  # one plan for the whole email
    settled: str = ""  # how the email ended: paid, or with a person
    calls: list[str] = field(default_factory=list)  # every call of the agent, in order, the blocked ones marked
    answer: str = ""

    def still_to_read(self) -> list[str]:
        """The look-ups that a concern on the list needs and that haven't answered yet."""
        needed = {LOOK_UPS[c["kind"]] for c in self.concerns if c["kind"] in LOOK_UPS}
        return sorted(needed - set(self.looked_up))

    def to_pay(self, number: int) -> dict[str, float]:
        """The open work that the look-up of one concern has found, with its amount."""
        found = self.looked_up.get(LOOK_UPS.get(self.concerns[number - 1]["kind"], ""), {})
        return {line["work"]: line["amount"] for line in found.get("to_pay", [])}


#   Good practice: split a multi-part request into a numbered list in a call of its own first, with a fixed JSON schema, so code can see which part nobody has handled yet.

#   Bad practice: handling a multi-part email in one pass: the model easily drops a part, as the second old version never looked up the account and missed the double premium.

# We define split(): it lists the concerns of an email (-> list) in a call of its own; if the call fails, the whole email is one concern of the kind other, for a person.
def split(client, email_text: str) -> list[dict]:
    # Step 1:

    # We send the email to the model with client.messages.create(), with SPLIT as system prompt and output_config asking for JSON in the CONCERNS schema.
    response = client.messages.create(
        model=MODEL, max_tokens=16000, system=SPLIT, messages=[{"role": "user", "content": email_text}],
        output_config={"format": {"type": "json_schema", "schema": CONCERNS}})

    # We try to read the list; a reply that isn't the JSON asked for raises an error.
    try:
        # We read the list with json.loads only from a reply that ended normally, with "end_turn"; any other leaves it empty (`if ... else`).
        concerns = json.loads(words(response))["concerns"] if response.stop_reason == "end_turn" else []
    except (KeyError, TypeError, ValueError):
        # A reply that isn't the JSON asked for leaves the list empty too.
        concerns = []

    # We return the list; an empty one becomes one concern of the kind other, which only a person can decide, so nothing is dropped.
    return concerns or [{"kind": "other", "request": "the whole email, because it could not be split"}]


# We define combine(): it builds one plan (-> dict) from the findings on all concerns, and raises ValueError with what has to be put right.
def combine(case: EmailCase, findings: list[dict]) -> dict:
    # We number the concerns from 1 with range().
    numbers = range(1, len(case.concerns) + 1)

    # If the findings' concern numbers, sorted, are not exactly 1, 2, ..., we raise a ValueError: one finding for each concern.
    if sorted(f["concern"] for f in findings) != list(numbers):
        raise ValueError(f"Give exactly one finding for each concern: {', '.join(map(str, numbers))}.")

    # If any finding is not a text or is empty (`:=` names the list as it tests it), we raise a ValueError naming its concerns.
    if silent := [str(f["concern"]) for f in findings if not isinstance(f["finding"], str) or not f["finding"].strip()]:
        raise ValueError(f"The finding for concern {', '.join(silent)} says nothing. A person may have to decide from it.")

    #   Good practice: combine all findings into one plan before acting, check it in code for work listed twice, and take the amounts from the records, not from the model's text.

    #   Bad practice: paying concern by concern, as the second old version did: the same drying work was paid twice, $870 instead of $620.

    # Step 5:

    # We start an empty dict: each piece of work -> the concerns it stands under.
    under: dict[str, list[int]] = {}

    # We go through every finding.
    for f in findings:
        # For each piece of work it wants paid, we append its concern number (setdefault starts an empty list the first time).
        for work in f["pay"]:
            under.setdefault(work, []).append(f["concern"])

    # We go through each piece of work and the concerns it stands under.
    for work, where in under.items():
        # If it stands under more than one concern, it is the same work, so we refuse the plan with a ValueError that tells the model to list it once.
        if len(where) > 1:
            raise ValueError(f"{work} stands under concerns {' and '.join(map(str, where))}. It is the same work: list it once.")

        # If no look-up found it open, we refuse it as well: case.to_pay(number) holds only what the records say.
        if work not in case.to_pay(where[0]):
            raise ValueError(f"The look-up for concern {where[0]} has no open work called {work}.")

    # We take each amount from the records with case.to_pay(), never from the model's text (the braces are a short for loop).
    lines = {work: case.to_pay(where[0])[work] for work, where in under.items()}

    # We add up the amounts with sum() and round to cents.
    total = round(sum(lines.values()), 2)

    # We return the plan: the total, its lines, why_a_person(case, total), and the findings sorted by concern number (key=lambda picks what to sort by).
    return {"total": total, "lines": lines, "why_a_person": why_a_person(case, total),
            "findings": [f["finding"] for f in sorted(findings, key=lambda f: f["concern"])]}


#   Good practice: check limits in code on the total of the whole plan, not on each payment, and hand the case to a person, with the reason, when it is over.

#   Bad practice: checking the limit payment by payment: two payments under the limit each pass, and together they go over it with nobody asked.

# We define why_a_person(): it returns the reason why this desk can't decide alone, as text (-> str), or '' when it can.
def why_a_person(case: EmailCase, total: float) -> str:
    # Step 6:

    # If the plan's total is over DESK_LIMIT, we return a reason that says by how much.
    if total > DESK_LIMIT:
        return f"${total:,.2f} is ${total - DESK_LIMIT:,.2f} over the ${DESK_LIMIT:,.2f} that this desk pays alone"

    # If a concern is of a kind with no tool at this desk (not in LOOK_UPS), a person decides that email too, so we return a reason naming those requests.
    if other := [c["request"] for c in case.concerns if c["kind"] not in LOOK_UPS]:
        return f"no tool of this desk fits: {'; '.join(other)}"

    # We return an empty reason: the desk may pay the plan alone.
    return ""
