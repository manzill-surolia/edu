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


def split(client, email_text: str) -> list[dict]:
    """The concerns of an email. If the call fails, the whole email is one concern of the kind other, for a person."""
    # Step 1: Decompose multi-concern customer requests into distinct items, in a call of their own.
    #
    #   Nora's email holds three concerns at once: the kitchen wall is wet again, $250 of the invoice was never paid, and a premium shows twice. Read in one pass, one of them easily gets lost, as in the second old version, which never called read_account. A numbered list in code lets the desk see which concern nobody has looked into yet.
    #
    #   Good practice: split a multi-part request into a numbered list in a call of its own first, with a fixed JSON schema, so code can see which part nobody has handled yet.
    #   Bad practice: handling a multi-part email in one pass: Claude easily drops a part, as the second old version never looked up the account and missed the double premium.
    #
    #   So a first call only lists the concerns, in a fixed shape set with structured outputs, CONCERNS, and code keeps the list in the EmailCase: split(client, email_text) makes that call.
    # client.messages.create(...) with output_config asks for JSON in the CONCERNS schema: each concern's request and kind.
    response = client.messages.create(
        model=MODEL, max_tokens=16000, system=SPLIT, messages=[{"role": "user", "content": email_text}],
        output_config={"format": {"type": "json_schema", "schema": CONCERNS}})
    # The list is read only from a reply that ended normally, with "end_turn"; any other leaves it empty.
    try:
        concerns = json.loads(words(response))["concerns"] if response.stop_reason == "end_turn" else []
    # A reply that isn't the JSON asked for leaves the list empty too.
    except (KeyError, TypeError, ValueError):
        concerns = []
    # An empty list becomes one concern of the kind other, which only a person can decide, so nothing is dropped.
    return concerns or [{"kind": "other", "request": "the whole email, because it could not be split"}]


def combine(case: EmailCase, findings: list[dict]) -> dict:
    """One plan from the findings on all concerns. Raises ValueError with what has to be put right."""
    numbers = range(1, len(case.concerns) + 1)
    if sorted(f["concern"] for f in findings) != list(numbers):
        raise ValueError(f"Give exactly one finding for each concern: {', '.join(map(str, numbers))}.")
    if silent := [str(f["concern"]) for f in findings if not isinstance(f["finding"], str) or not f["finding"].strip()]:
        raise ValueError(f"The finding for concern {', '.join(silent)} says nothing. A person may have to decide from it.")
    # Step 5: Put all findings side by side before synthesizing a unified resolution, so each work is paid once.
    #
    #   Each finding is right on its own: concern 1 says pay the drying and the plaster, concern 2 says pay the drying. Paid one by one, as in the second old version, the drying is paid twice: $870.00 instead of $620.00. Only with all findings in one plan can the desk see that two concerns ask for the same work.
    #
    #   Good practice: combine all findings into one plan before acting, check it in code for work listed twice, and take the amounts from the records, not from Claude's text.
    #   Bad practice: paying concern by concern, as the second old version did: the same drying work was paid twice, $870 instead of $620.
    #
    #   So Claude sends one finding per concern to combine_findings, and code refuses work listed twice or found by no look-up; the amounts come from the look-ups, not from Claude: combine(case, findings) makes the plan.
    # under maps each piece of work to the concerns whose findings ask to pay it.
    under: dict[str, list[int]] = {}
    for f in findings:
        for work in f["pay"]:
            under.setdefault(work, []).append(f["concern"])
    # Work under two concerns is the same work, so the plan is refused and Claude is told to list it once.
    for work, where in under.items():
        if len(where) > 1:
            raise ValueError(f"{work} stands under concerns {' and '.join(map(str, where))}. It is the same work: list it once.")
        # Work that no look-up found open is refused as well: case.to_pay(number) holds only what the records say.
        if work not in case.to_pay(where[0]):
            raise ValueError(f"The look-up for concern {where[0]} has no open work called {work}.")

    lines = {work: case.to_pay(where[0])[work] for work, where in under.items()}
    total = round(sum(lines.values()), 2)
    return {"total": total, "lines": lines, "why_a_person": why_a_person(case, total),
            "findings": [f["finding"] for f in sorted(findings, key=lambda f: f["concern"])]}


def why_a_person(case: EmailCase, total: float) -> str:
    """The reason why this desk can't decide alone, or '' when it can."""
    # Step 6: Check the limit on the sum of the whole plan, escalating to human agents above it.
    #
    #   This desk may pay up to $500 for one email without a person. Checked payment by payment, $250 for the drying and $370 for the plaster would each pass, and $620 would go out. The limit is for the whole email, so it has to be checked on the plan's total.
    #
    #   Good practice: check limits in code on the total of the whole plan, not on each payment, and hand the case to a person, with the reason, when it is over.
    #   Bad practice: checking the limit payment by payment: two payments under the limit each pass, and together they go over it with nobody asked.
    #
    #   So the plan's total is compared with DESK_LIMIT, and above it the reason names the limit and by how much it is passed, so the gate refuses pay_claim and Claude must use hand_to_person: why_a_person(case, total) gives that reason.
    # Above DESK_LIMIT the reason says by how much, such as "$620.00 is $120.00 over the $500.00 that this desk pays alone".
    if total > DESK_LIMIT:
        return f"${total:,.2f} is ${total - DESK_LIMIT:,.2f} over the ${DESK_LIMIT:,.2f} that this desk pays alone"
    # A concern of the kind other has no tool at this desk, so a person decides that email too.
    if other := [c["request"] for c in case.concerns if c["kind"] not in LOOK_UPS]:
        return f"no tool of this desk fits: {'; '.join(other)}"
    # An empty reason means that the desk may pay the plan alone.
    return ""
