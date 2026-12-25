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

# Names for the types below, from the inside out.
# The numbers of some concerns on the list: [1, 2]
ConcernNumbers = list[int]

# Each piece of work -> the concerns it stands under: {"drying": [1, 2]}
ConcernsOfWork = dict[str, ConcernNumbers]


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

# split(): lists the concerns of an email, in a call of its own.
#   def split(...)   makes a function with this name
#   client           the connection to the model
#   email_text: str  input: the customer's email, as one text
#   -> list[dict]    returns the concerns, each a dict with its kind and
#                    its request; never an empty list
def split(client, email_text: str) -> list[dict]:
    # Step 1:

    # One call to the model that only lists the concerns, as JSON.
    #   client.messages.create(...)  sends one request to the model
    #   model=MODEL                  which model answers
    #   max_tokens=16000             the longest answer allowed, in tokens
    #   system=SPLIT                 the instructions: list the concerns
    #   messages=[{...}]             one message from the user: the email
    #   output_config={...}          the answer must be JSON in this shape
    #   "schema": CONCERNS           the shape: a list of concerns
    response = client.messages.create(
        model=MODEL, max_tokens=16000, system=SPLIT, messages=[{"role": "user", "content": email_text}],
        output_config={"format": {"type": "json_schema", "schema": CONCERNS}})

    # We try to read the list; a reply that isn't the JSON asked for raises an error.
    try:
        # The list of concerns, only from a reply that ended normally.
        #   words(response)   the text of the reply
        #   json.loads(...)   turns the JSON text into a dict
        #   ["concerns"]      reads the list under "concerns"
        #   A if ... else []  A when the reply ended with "end_turn";
        #                     any other end leaves the list empty
        concerns = json.loads(words(response))["concerns"] if response.stop_reason == "end_turn" else []
    except (KeyError, TypeError, ValueError):
        # A reply that isn't the JSON asked for leaves the list empty too.
        concerns = []

    # We return the list; an empty one becomes one concern, so nothing is dropped.
    #   concerns or [...]       the list behind "or" when concerns is empty
    #   {"kind": "other", ...}  the whole email as one concern
    #   "other"                 a kind that only a person can decide
    return concerns or [{"kind": "other", "request": "the whole email, because it could not be split"}]


# combine(): builds one plan from the findings on all concerns.
#   def combine(...)      makes a function with this name
#   case: EmailCase       input: the record of this email
#   findings: list[dict]  input: the model's findings, one per concern
#   -> dict               returns the plan: total, lines, findings and
#                         why a person decides. A plan that is not
#                         right stops with a ValueError saying why
def combine(case: EmailCase, findings: list[dict]) -> dict:
    # We number the concerns from 1: 1, 2, 3 for three concerns.
    #   len(case.concerns)  how many concerns the email has: 3
    #   range(1, ... + 1)   the numbers from 1 up to that count
    numbers = range(1, len(case.concerns) + 1)

    # There must be exactly one finding for each concern.
    #   f["concern"] for f in findings  the concern number of each finding
    #   sorted(...)                     puts the numbers in order: [1, 2, 3]
    #   != list(numbers)                true when that is not [1, 2, 3]
    #   raise ValueError(...)           stops here with an error
    #   map(str, numbers)               each number as a text: "1"
    #   ', '.join(...)                  puts ", " between them: "1, 2, 3"
    if sorted(f["concern"] for f in findings) != list(numbers):
        raise ValueError(f"Give exactly one finding for each concern: {', '.join(map(str, numbers))}.")

    # Every finding must say something: a person may decide from it.
    #   silent := [...]           makes a list and names it, inside the if
    #   str(f["concern"])         the finding's concern number, as a text
    #   not isinstance(..., str)  true when the finding is not a text
    #   not f["finding"].strip()  true when it is empty or only spaces
    #   raise ValueError(...)     stops here and names those concerns
    if silent := [str(f["concern"]) for f in findings if not isinstance(f["finding"], str) or not f["finding"].strip()]:
        raise ValueError(f"The finding for concern {', '.join(silent)} says nothing. A person may have to decide from it.")

    #   Good practice: combine all findings into one plan before acting, check it in code for work listed twice, and take the amounts from the records, not from the model's text.

    #   Bad practice: paying concern by concern, as the second old version did: the same drying work was paid twice, $870 instead of $620.

    # Step 5:

    # We start an empty dict: each piece of work -> the concerns it stands under.
    under: ConcernsOfWork = {}

    # We go through every finding.
    for f in findings:
        # For each piece of work it wants paid, we note the concern's number.
        #   for work in f["pay"]        goes through this finding's work
        #   under.setdefault(work, [])  the list for this work; an empty
        #                               one the first time
        #   .append(f["concern"])       adds the concern's number to it
        for work in f["pay"]:
            under.setdefault(work, []).append(f["concern"])

    # We go through each piece of work and the concerns it stands under.
    #   under.items()           pairs: "drying" and [1, 2]
    #   for work, where in ...  takes each pair apart into two names
    for work, where in under.items():
        # Under more than one concern it is the same work: we refuse the plan.
        #   len(where) > 1         true when two concerns list this work
        #   raise ValueError(...)  stops here: the model has to list it once
        #   map(str, where)        each number as a text: "1", "2"
        #   ' and '.join(...)      puts " and " between them: "1 and 2"
        if len(where) > 1:
            raise ValueError(f"{work} stands under concerns {' and '.join(map(str, where))}. It is the same work: list it once.")

        # Work that no look-up found open is refused as well.
        #   where[0]               the one concern this work stands under
        #   case.to_pay(where[0])  that concern's open work in the records:
        #                          {"drying": 250.0}
        #   work not in ...        true when the records don't have it
        if work not in case.to_pay(where[0]):
            raise ValueError(f"The look-up for concern {where[0]} has no open work called {work}.")

    # Each amount comes from the records, never from the model's text.
    #   {work: ... for ...}          makes a dict: work -> its amount
    #   for work, where in ...       goes through under, pair by pair
    #   case.to_pay(where[0])[work]  the amount that the look-up found
    lines = {work: case.to_pay(where[0])[work] for work, where in under.items()}

    # The plan's total, in dollars and cents.
    #   lines.values()  the amounts, without the names of the work
    #   sum(...)        adds them up: 620.0
    #   round(..., 2)   rounds to two places behind the point: cents
    total = round(sum(lines.values()), 2)

    # We return the plan, a dict with four keys.
    #   "total": total               the sum
    #   "lines": lines               each piece of work and its amount
    #   why_a_person(case, total)    why a person must decide, or ""
    #   [f["finding"] for f in ...]  only the text of each finding
    #   sorted(findings, key=...)    the findings, in the order of the list
    #   lambda f: f["concern"]       a small function without a name: it
    #                                gives a finding's concern number,
    #                                and sorted() puts them in that order
    return {"total": total, "lines": lines, "why_a_person": why_a_person(case, total),
            "findings": [f["finding"] for f in sorted(findings, key=lambda f: f["concern"])]}


#   Good practice: check limits in code on the total of the whole plan, not on each payment, and hand the case to a person, with the reason, when it is over.

#   Bad practice: checking the limit payment by payment: two payments under the limit each pass, and together they go over it with nobody asked.

# why_a_person(): the reason why this desk can't decide alone.
#   def why_a_person(...)  makes a function with this name
#   case: EmailCase        input: the record of this email
#   total: float           input: the plan's total, 620.0
#   -> str                 returns the reason as a text, or "" when the
#                          desk may pay the plan alone
def why_a_person(case: EmailCase, total: float) -> str:
    # Step 6:

    # If the plan's total is over DESK_LIMIT, we return a reason that says by how much.
    #   total > DESK_LIMIT  true when the plan is over 500.00 dollars
    #   {total:,.2f}        the total with cents: 620.00; a comma from 1,000
    #   total - DESK_LIMIT  how far it is over: 120.00
    if total > DESK_LIMIT:
        return f"${total:,.2f} is ${total - DESK_LIMIT:,.2f} over the ${DESK_LIMIT:,.2f} that this desk pays alone"

    # A concern that no tool of this desk fits goes to a person too.
    #   other := [...]             makes a list and names it, inside the if
    #   c["request"] for c in ...  the request of each such concern
    #   c["kind"] not in LOOK_UPS  true for the kind "other": no tool
    #   '; '.join(other)           puts "; " between the requests
    if other := [c["request"] for c in case.concerns if c["kind"] not in LOOK_UPS]:
        return f"no tool of this desk fits: {'; '.join(other)}"

    # We return an empty reason: the desk may pay the plan alone.
    return ""
