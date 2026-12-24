"""
The payout desk's three tools, and the code that names each failure.

  run_tool()   returns the tool's data, or raises a Failure with its
               category
  call_tool()  turns both into an MCP tool result, so nothing ever
               crashes in front of Claude

The customer comes from the sign-in and is never a tool's input.
  - So Claude can't open or pay someone else's claim.
escalate_request is described here, but errors/recovery.py runs it:
  - the right team depends on the errors before it.
"""

from __future__ import annotations

import json
from datetime import date

from backend import payouts, store
from descriptions.contracts import schema
from descriptions.lookups import input_problem, ok, verify_claim_against_policy
from errors.failures import Category, Failure

WEEKLY_LIMIT = 500.00  # dollars that this desk may pay one customer in a week
CLAIM = {"type": "string", "pattern": r"^TC-\d+$", "description": "A claim number such as TC-118"}

TOOLS = [
    {"name": "find_claims",
     "description": """PURPOSE: Lists the claims of the customer who is signed in, with what can be paid for each.
INPUT: since, the first day to look at, such as 2026-11-15. For all claims of this year: 2026-01-01.
RETURNS: since, claims (for each one claim_id, what, date, payable and paid in dollars), total (0 means that there are none).
USE WHEN: the customer asks which claims there are, or you need the amount of a claim.
NOT FOR: moving money: use send_payout.
EXAMPLE: "Do you have any claims of mine from this summer?" -> {"since": "2026-06-01"}""",
     "input_schema": schema(since={"type": "string", "pattern": r"^\d{4}-\d\d-\d\d$", "description": "A day such as 2026-11-15"})},
    {"name": "send_payout",
     "description": """PURPOSE: Sends money for one claim to the customer's bank account.
INPUT: claim_id, such as TC-118. amount, in dollars: all that find_claims calls payable, or a part of it.
RETURNS: claim_id, amount (what went out), still_payable (what is left of the claim), transfer_id.
USE WHEN: the customer wants the money for a claim.
NOT FOR: a question about claims: use find_claims. Something that only a person can decide: use escalate_request.
EXAMPLE: "Please pay out TC-127." -> {"claim_id": "TC-127", "amount": 90}""",
     "input_schema": schema(claim_id=CLAIM, amount={"type": "number", "minimum": 0.01, "maximum": 99999,
                                                    "description": "A number of dollars from 0.01 to 99999, such as 90"})},
    {"name": "escalate_request",
     "description": """PURPOSE: Gives the customer's request to a person. The right team is chosen from the error, not by you.
INPUT: claim_id, such as TC-118, or none when it is about no single claim. note, what the customer wants and what is in the way.
RETURNS: ticket_id, team (who will write to the customer).
USE WHEN: an error needs a person, or the customer asks for one.
NOT FOR: a wrong input: correct it and use find_claims or send_payout again.
EXAMPLE: "I'd like a person to look at TC-129." -> {"claim_id": "TC-129", "note": "Wants a person to look at TC-129."}""",
     "input_schema": schema(claim_id={"type": "string", "pattern": r"^(TC-\d+|none)$", "description": "A claim number such as TC-118, or none"},
                            note={"type": "string", "description": "One or two sentences for the person who takes over"})},
]
SCHEMAS = {tool["name"]: tool["input_schema"] for tool in TOOLS}


# We define find_claims(): it lists the signed-in customer's claims from the day since on, with what each still pays, as a dict (-> dict).
def find_claims(customer_id: str, since: str) -> dict:
    # We test the day with date.fromisoformat(): 2026-02-31 has the right form, but a search from there would find "nothing".
    try:
        date.fromisoformat(since)

    # If it is no real day, a ValueError comes, and we raise a validation Failure that asks from which day to look (`from None` hides the first error).
    except ValueError:
        raise Failure(Category.VALIDATION, "From which day on should we look?", f"There is no day {since}.") from None

    #   Good practice: Return "found nothing" as a normal result and "could not reach it" as an error, because the model passes an empty list on as a true "there are none".

    #   Bad practice: Returning an empty list when the archive didn't answer: the model tells the customer she has no claims, a wrong answer that looks just like the true one.

    # Step 4:

    # We try to read the archive; if it doesn't answer, the except below turns that into an error.
    try:
        # store.claims_of(customer_id) reads the archive, and we keep the claims from since on; a list with no claim in it is still an answer.
        claims = [c for c in store.claims_of(customer_id) if c["date"] >= since]

    # A TimeoutError or ConnectionError means the archive never answered: we raise an access failure, Category.TRANSIENT with is_retryable=True.
    except (TimeoutError, ConnectionError) as problem:
        raise Failure(Category.TRANSIENT, "We can't open your claims at the moment.", f"The claims archive: {problem}.",
                      is_retryable=True) from None

    # We return each claim with its amounts() (`**` puts payable and paid in); claims [] with total 0 is the valid empty result, without an error.
    return {"since": since, "claims": [{"claim_id": c["claim_id"], "what": c["what"], "date": c["date"], **amounts(c["claim_id"])}
                                       for c in claims], "total": len(claims)}


def amounts(claim_id: str) -> dict:
    """What the policy still pays for a claim, and what was paid for it already."""
    paid = round(sum(p["amount"] for p in payouts.paid_for(claim_id)), 2)
    return {"payable": round(verify_claim_against_policy(claim_id)["payable"] - paid, 2), "paid": paid}


def send_payout(customer_id: str, claim_id: str, amount: float) -> dict:
    amount = round(amount, 2)
    check_rules(customer_id, claim_id, amount)
    # The key is the same until the bank confirms, whatever happens in between. So a repeated call can't pay twice.
    key = f"{claim_id}-{len(payouts.paid_for(claim_id)) + 1}"
    payouts.OPEN[claim_id] = {"customer_id": customer_id, "amount": amount}
    try:
        booked = payouts.transfer(key, customer_id, amount)
    except (TimeoutError, ConnectionError) as problem:
        raise Failure(Category.TRANSIENT, "The bank has not confirmed your payout yet.", f"The bank: {problem}. Transfer key {key}.",
                      is_retryable=True) from None
    payouts.confirm(claim_id, booked)
    return {"claim_id": claim_id, "amount": booked["amount"], "still_payable": amounts(claim_id)["payable"],
            "transfer_id": booked["transfer_id"]}


# We define check_rules(): it checks everything that has to be right before money moves, and returns nothing (-> None) when nothing speaks against the payout.
def check_rules(customer_id: str, claim_id: str, amount: float) -> None:
    # We look the claim up in store.CLAIMS with get(), which gives None for a number that isn't there.
    claim = store.CLAIMS.get(claim_id)

    # If there is no such claim, or its policy is someone else's, we raise a validation Failure, with the same words for both, so it says nothing about others.
    if not claim or store.POLICIES[claim["policy_id"]] != customer_id:
        raise Failure(Category.VALIDATION, f"We can't see a claim {claim_id} of yours. Could you check the number?",
                      f"{customer_id} has no claim {claim_id}. find_claims lists the ones there are.")

    # We ask verify_claim_against_policy() whether the policy covers the claim, and what it pays.
    cover = verify_claim_against_policy(claim_id)

    # If it is not covered, we raise a business Failure with the policy's reason and its own sentence, and two things still possible.
    if not cover["is_covered"]:
        raise Failure(Category.BUSINESS, f"Your policy doesn't pay for {claim_id}: {cover['reason']}.",
                      f"{claim_id} is not covered. The policy says: {cover['source_quote']}",
                      suggested_alternatives=["explain the reason", "escalate_request, if the customer disagrees"])

    # We look in payouts.OPEN for a payout of this claim that the bank has not confirmed yet.
    waiting = payouts.OPEN.get(claim_id)

    # If one is waiting with another amount, we raise a transient Failure: that money may be out already, so no other amount goes before the bank confirms.
    if waiting and waiting["amount"] != amount:
        raise Failure(Category.TRANSIENT, "The bank has not confirmed your payout yet.",
                      f"${waiting['amount']:,.2f} for {claim_id} may be out already. No other amount before the bank has confirmed it.")

    # We take from amounts() what the policy still pays for the claim, after the deductible and earlier payouts.
    payable = amounts(claim_id)["payable"]

    # If nothing is left (payable <= 0), we raise a business Failure: the claim is paid already.
    if payable <= 0:
        raise Failure(Category.BUSINESS, f"{claim_id} is paid already.", f"{claim_id}: nothing is left to pay.")

    # If more is asked than is payable, we raise a business Failure that offers the payable amount, in partial_results and suggested_alternatives.
    if amount > payable:
        raise Failure(Category.BUSINESS, f"For {claim_id} your policy pays ${payable:,.2f}, after the deductible and earlier payouts.",
                      f"Asked for ${amount:,.2f}, payable ${payable:,.2f}.", partial_results={"payable": payable},
                      suggested_alternatives=[f"send_payout with {payable:.2f} or less"])

    #   Good practice: Give a rule's "no" a plain sentence for the customer and the options still open, so the model can offer what is possible instead of guessing or giving up.

    #   Bad practice: Sending a bare "not allowed" for a rule: the model has nothing true to tell the customer, so it may make up a reason or retry a call that can't work.

    # Step 6:

    # We add up with payouts.this_week() what the customer got this week, payouts the bank hasn't confirmed included, except the one waiting for this claim (besides=claim_id).
    had = payouts.this_week(customer_id, besides=claim_id)

    # We work out what is left of WEEKLY_LIMIT ($500) this week, rounded to cents and never below zero (max() with 0.0).
    left = max(0.0, round(WEEKLY_LIMIT - had, 2))

    # If the amount is over what is left, we raise a Failure of Category.BUSINESS, so is_retryable keeps its default, False.
    if amount > left:
        # offer says what can go out now and when the rest can, or, with nothing left (`if … else`), that the next payout goes next week.
        offer = (f": ${left:,.2f} now, the rest from next week" if left else
                 ", and you have had that this week. The next payout can go out next week")

        # We raise it with a question for the customer, the figures for the agent, available_now in partial_results, and a send_payout offer only when left is over zero.
        raise Failure(Category.BUSINESS,
                      f"We can pay ${WEEKLY_LIMIT:,.2f} a week{offer}, or a manager decides about all of it. What do you prefer?",
                      f"Weekly limit ${WEEKLY_LIMIT:,.2f}, this week so far ${had:,.2f}, asked for ${amount:,.2f}.",
                      partial_results={"available_now": left},
                      suggested_alternatives=[*([f"send_payout with {left:.2f}"] if left else []),
                                              "escalate_request, if the customer wants all of it now"])


HANDLERS = {"find_claims": find_claims, "send_payout": send_payout}


#   Good practice: Choose each error's category in the code where it fails, because only there is the cause known, and the model can act only on the kind it is told.

#   Bad practice: Guessing the kind later from the message text, or leaving it to the model: a locked account can then look like a slow system and be retried, not sent to a person.

# We define run_tool(): it runs one tool for the signed-in customer and returns its data (-> dict), or raises a Failure with the category chosen where it fails.
def run_tool(name: str, args: dict, customer_id: str) -> dict:
    # Step 3:

    # If HANDLERS has no tool of that name, we raise a validation Failure.
    if name not in HANDLERS:
        raise Failure(Category.VALIDATION, "That can't be done here.", f"There is no tool {name}.")

    # input_problem(SCHEMAS[name], args) checks the input against the tool's schema, such as a claim number without "TC-"; a problem is a validation Failure.
    if problem := input_problem(SCHEMAS[name], args):
        raise Failure(Category.VALIDATION, "Could you check the claim number, the amount or the day?", problem)

    # If the account in payouts.ACCOUNTS is not "active", we raise a permission Failure, before anything about a claim is read or paid.
    if payouts.ACCOUNTS.get(customer_id) != "active":
        raise Failure(Category.PERMISSION, "Your account is locked, and we have to check it first.",
                      f"Account {customer_id} is locked. Show nothing, pay nothing.")

    # HANDLERS[name](customer_id, **args) runs the tool (`**` passes a dict as named arguments); in send_payout(), check_rules() raises the business errors, and a bank that doesn't answer a transient one.
    return HANDLERS[name](customer_id, **args)


def call_tool(name: str, args: dict, customer_id: str) -> dict:
    """The result that an MCP server would send back for this call. Always a result, never a crash."""
    action = f"{name} {json.dumps(args)}"
    try:
        return ok(run_tool(name, args, customer_id))
    except Failure as failure:
        return failure.as_result(action)
    except Exception as fault:  # our own mistake: no details for Claude, and never a second try with money
        return Failure(Category.UNKNOWN, "Something went wrong on our side.", f"{type(fault).__name__} in {name}.").as_result(action)
