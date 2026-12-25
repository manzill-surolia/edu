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


# find_claims(): lists the signed-in customer's claims from a day on.
#   def find_claims(...)  makes a function with this name
#   customer_id: str      input: the signed-in customer, "C-41"
#   since: str            input: the first day to look at, "2026-12-01"
#   -> dict               returns the claims, with what each still pays,
#                         and how many there are
def find_claims(customer_id: str, since: str) -> dict:
    # We test the day with date.fromisoformat(): 2026-02-31 has the right form, but a search from there would find "nothing".
    try:
        date.fromisoformat(since)

    # If it is no real day, a ValueError comes, and we raise a validation Failure that asks from which day to look.
    #   except ValueError       catches the error of a day that isn't one
    #   Category.VALIDATION     the kind: the input is wrong
    #   "From which day ...?"   user_message: for the customer
    #   f"There is no day ..."  system_message: for the agent, with the day
    #   from None               hides the ValueError behind the Failure
    except ValueError:
        raise Failure(Category.VALIDATION, "From which day on should we look?", f"There is no day {since}.") from None

    #   Good practice: Return "found nothing" as a normal result and "could not reach it" as an error, because the model passes an empty list on as a true "there are none".

    #   Bad practice: Returning an empty list when the archive didn't answer: the model tells the customer she has no claims, a wrong answer that looks just like the true one.

    # Step 4:

    # We try to read the archive; if it doesn't answer, the except below turns that into an error.
    try:
        # We read the archive with store.claims_of(): all claims of the customer "C-41", each a dict.
        all_claims = store.claims_of(customer_id)

        # We start the list claims empty; a list with no claim in it is still an answer.
        claims = []

        # We go through the customer's claims one at a time with a for loop; claim is one claim.
        for claim in all_claims:
            # If the claim's date is the day since or a later one, we append it to claims.
            if claim["date"] >= since:
                claims.append(claim)

    # A TimeoutError or ConnectionError means the archive never answered: we raise an access failure, Category.TRANSIENT with is_retryable=True.
    #   except (..., ...) as problem  catches either error; problem holds it
    #   Category.TRANSIENT            the kind: a system is slow or down
    #   "We can't open ..."           user_message: for the customer
    #   f"The claims archive: ..."    system_message: with the error's text
    #   is_retryable=True             the same call may work a moment later
    #   from None                     hides the first error behind ours
    except (TimeoutError, ConnectionError) as problem:
        raise Failure(Category.TRANSIENT, "We can't open your claims at the moment.", f"The claims archive: {problem}.",
                      is_retryable=True) from None

    # We return each claim with its amounts; claims [] with total 0 is the valid empty result, without an error.
    #   {"since": since, ...}    the dict that the tool gives back
    #   [{...} for c in claims]  a short for loop: a new dict for each claim
    #   c["claim_id"]            reads the claim's number: "TC-118"
    #   **amounts(...)           puts payable and paid into the same dict
    #   len(claims)              how many claims; 0 for an empty list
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


# check_rules(): checks all that has to be right before money moves.
#   def check_rules(...)  makes a function with this name
#   customer_id: str      input: the signed-in customer, "C-41"
#   claim_id: str         input: the claim to pay, "TC-118"
#   amount: float         input: the dollars asked for, 565.0
#   -> None               returns nothing: it raises a Failure when
#                         something speaks against the payout
def check_rules(customer_id: str, claim_id: str, amount: float) -> None:
    # We look the claim up in store.CLAIMS with get(), which gives None for a number that isn't there.
    claim = store.CLAIMS.get(claim_id)

    # If there is no such claim, or its policy is someone else's, we raise a validation Failure, with the same words for both, so it says nothing about others.
    #   not claim                    true when get() gave None
    #   store.POLICIES[...]          the customer who holds its policy
    #   != customer_id               true when that is someone else
    #   Category.VALIDATION          the kind: the input is wrong
    #   f"We can't see ..."          user_message: for the customer
    #   f"{customer_id} has no ..."  system_message: for the agent
    if not claim or store.POLICIES[claim["policy_id"]] != customer_id:
        raise Failure(Category.VALIDATION, f"We can't see a claim {claim_id} of yours. Could you check the number?",
                      f"{customer_id} has no claim {claim_id}. find_claims lists the ones there are.")

    # We ask verify_claim_against_policy() whether the policy covers the claim, and what it pays.
    cover = verify_claim_against_policy(claim_id)

    # If it is not covered, we raise a business Failure with the policy's reason and its own sentence, and two things still possible.
    #   not cover["is_covered"]       true when the policy doesn't pay
    #   Category.BUSINESS             the kind: a rule says no
    #   {cover['reason']}             why not, for the customer
    #   {cover['source_quote']}       the policy's sentence, for the agent
    #   suggested_alternatives=[...]  what the model can still do
    if not cover["is_covered"]:
        raise Failure(Category.BUSINESS, f"Your policy doesn't pay for {claim_id}: {cover['reason']}.",
                      f"{claim_id} is not covered. The policy says: {cover['source_quote']}",
                      suggested_alternatives=["explain the reason", "escalate_request, if the customer disagrees"])

    # We look in payouts.OPEN for a payout of this claim that the bank has not confirmed yet.
    waiting = payouts.OPEN.get(claim_id)

    # If one is waiting with another amount, we raise a transient Failure: that money may be out already, so no other amount goes before the bank confirms.
    #   waiting and ...              only when a payout is waiting at all
    #   waiting["amount"] != amount  true when it was for another amount
    #   Category.TRANSIENT           the kind: a system is slow or down
    #   Failure(...)                 has no is_retryable=True, so it stays
    #                                False: this call isn't repeated
    #   ${waiting['amount']:,.2f}    the amount that waits: $90.00
    #   :,.2f                        writes 1180 as 1,180.00
    if waiting and waiting["amount"] != amount:
        raise Failure(Category.TRANSIENT, "The bank has not confirmed your payout yet.",
                      f"${waiting['amount']:,.2f} for {claim_id} may be out already. No other amount before the bank has confirmed it.")

    # We take from amounts() what the policy still pays for the claim, after the deductible and earlier payouts.
    #   amounts(claim_id)  a dict: {"payable": 565.0, "paid": 0}
    #   ["payable"]        reads the value under "payable" from it
    payable = amounts(claim_id)["payable"]

    # If nothing is left (payable <= 0), we raise a business Failure: the claim is paid already.
    #   Category.BUSINESS            the kind: a rule says no
    #   f"... is paid already."      user_message: for the customer
    #   f"...: nothing is left ..."  system_message: for the agent
    if payable <= 0:
        raise Failure(Category.BUSINESS, f"{claim_id} is paid already.", f"{claim_id}: nothing is left to pay.")

    # If more is asked than is payable, we raise a business Failure that offers the payable amount, in partial_results and suggested_alternatives.
    #   amount > payable              true when more is asked than is left
    #   ${payable:,.2f}               payable, written the same way: $565.00
    #   partial_results={...}         what is still possible, as a number
    #   suggested_alternatives=[...]  what the model can do instead
    #   {payable:.2f}                 two decimals, no comma: 565.00
    if amount > payable:
        raise Failure(Category.BUSINESS, f"For {claim_id} your policy pays ${payable:,.2f}, after the deductible and earlier payouts.",
                      f"Asked for ${amount:,.2f}, payable ${payable:,.2f}.", partial_results={"payable": payable},
                      suggested_alternatives=[f"send_payout with {payable:.2f} or less"])

    #   Good practice: Give a rule's "no" a plain sentence for the customer and the options still open, so the model can offer what is possible instead of guessing or giving up.

    #   Bad practice: Sending a bare "not allowed" for a rule: the model has nothing true to tell the customer, so it may make up a reason or retry a call that can't work.

    # Step 6:

    # We add up with payouts.this_week() what the customer got this week, payouts the bank hasn't confirmed included.
    #   payouts.this_week(...)  the dollars so far this week: 0, or 500
    #   besides=claim_id        leaves out one that waits for this claim
    had = payouts.this_week(customer_id, besides=claim_id)

    # We work out what is left of WEEKLY_LIMIT ($500) this week, rounded to cents and never below zero.
    #   WEEKLY_LIMIT - had  500.00 less what the customer got this week
    #   round(..., 2)       rounds it to cents
    #   max(0.0, ...)       the larger of the two, so never below zero
    left = max(0.0, round(WEEKLY_LIMIT - had, 2))

    # If the amount is over what is left, we raise a Failure of Category.BUSINESS, so is_retryable keeps its default, False.
    if amount > left:
        # If something is left this week (left is not 0.0), we offer that much now; else we say that the week is used up.
        if left:
            # offer tells the customer what can go out now, and that the rest can from next week.
            #   ${left:,.2f}  left with cents: "$500.00"
            offer = f": ${left:,.2f} now, the rest from next week"

            # The model may then pay that much now, so we put a send_payout offer in the list payout_offer.
            #   {left:.2f}  two decimals, no comma: "500.00"
            payout_offer = [f"send_payout with {left:.2f}"]
        else:
            # With nothing left, offer says that the week is used up, and that the next payout can go out next week.
            offer = ", and you have had that this week. The next payout can go out next week"

            # With nothing to pay now, payout_offer is an empty list: the model is offered no send_payout of 0.00, which the schema refuses.
            payout_offer = []

        # We raise it with a question for the customer, the figures for the agent, available_now in partial_results, and a send_payout offer only when left is over zero.
        #   Category.BUSINESS            the kind: a rule says no
        #   f"We can pay ...{offer}..."  user_message, with offer inside it
        #   f"Weekly limit ..."          system_message: the three figures
        #   partial_results={...}        what can go out now: 500.0
        #   *payout_offer                lays that list out in the new list
        #   "escalate_request, if ..."   always offered: a manager decides
        raise Failure(Category.BUSINESS,
                      f"We can pay ${WEEKLY_LIMIT:,.2f} a week{offer}, or a manager decides about all of it. What do you prefer?",
                      f"Weekly limit ${WEEKLY_LIMIT:,.2f}, this week so far ${had:,.2f}, asked for ${amount:,.2f}.",
                      partial_results={"available_now": left},
                      suggested_alternatives=[*payout_offer,
                                              "escalate_request, if the customer wants all of it now"])


HANDLERS = {"find_claims": find_claims, "send_payout": send_payout}


#   Good practice: Choose each error's category in the code where it fails, because only there is the cause known, and the model can act only on the kind it is told.

#   Bad practice: Guessing the kind later from the message text, or leaving it to the model: a locked account can then look like a slow system and be retried, not sent to a person.

# run_tool(): runs one tool, or raises a Failure that names its kind.
#   def run_tool(...)  makes a function with this name
#   name: str          input: the tool's name, "send_payout"
#   args: dict         input: what the model filled in for the tool,
#                      {"claim_id": "TC-118", "amount": 565}
#   customer_id: str   input: the signed-in customer, "C-41"
#   -> dict            returns the tool's data; a failure is raised, with
#                      the category chosen where it fails
def run_tool(name: str, args: dict, customer_id: str) -> dict:
    # Step 3:

    # If HANDLERS has no tool of that name, we raise a validation Failure.
    #   name not in HANDLERS        true when HANDLERS has no such tool
    #   Category.VALIDATION         the kind: the input is wrong
    #   "That can't be done here."  user_message: for the customer
    #   f"There is no tool ..."     system_message: for the agent
    if name not in HANDLERS:
        raise Failure(Category.VALIDATION, "That can't be done here.", f"There is no tool {name}.")

    # input_problem() checks the input against the tool's schema, such as a claim number without "TC-": problem is what is wrong, or None.
    #   SCHEMAS[name]             the tool's input schema, found by its name
    #   input_problem(..., args)  what is wrong, as a text; None if nothing
    problem = input_problem(SCHEMAS[name], args)

    # If there is a problem, we raise a validation Failure: the model has to change the input, so the same call is not repeated.
    #   Category.VALIDATION  the kind: the input is wrong
    #   problem              system_message, for the agent:
    #                        "claim_id can't be '127'. A claim ..."
    if problem:
        raise Failure(Category.VALIDATION, "Could you check the claim number, the amount or the day?", problem)

    # If the account in payouts.ACCOUNTS is not "active", we raise a permission Failure, before anything about a claim is read or paid.
    #   payouts.ACCOUNTS.get(...)      the account: "active" or "locked"
    #   != "active"                    true for a locked one, such as "C-42"
    #   Category.PERMISSION            the kind: this account may not do it
    #   "Your account is locked, ..."  user_message: for the customer
    #   f"Account ... is locked. ..."  system_message: for the agent
    if payouts.ACCOUNTS.get(customer_id) != "active":
        raise Failure(Category.PERMISSION, "Your account is locked, and we have to check it first.",
                      f"Account {customer_id} is locked. Show nothing, pay nothing.")

    # We run the tool and return its data; in send_payout(), check_rules() raises the business errors, and a bank that doesn't answer a transient one.
    #   HANDLERS[name]      the tool's function, such as send_payout
    #   (customer_id, ...)  calls it for the signed-in customer
    #   **args              passes the dict as named arguments:
    #                       claim_id="TC-118", amount=565
    return HANDLERS[name](customer_id, **args)


def call_tool(name: str, args: dict, customer_id: str) -> dict:
    """The result that an MCP server would send back for this call. Always a result, never a crash."""
    action = f"{name} {json.dumps(args)}"
    try:
        return ok(run_tool(name, args, customer_id))
    except Failure as failure:
        return failure.as_result(action)
    except Exception as fault:  # our own mistake: no details for the model, and never a second try with money
        return Failure(Category.UNKNOWN, "Something went wrong on our side.", f"{type(fault).__name__} in {name}.").as_result(action)
