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


def find_claims(customer_id: str, since: str) -> dict:
    try:
        date.fromisoformat(since)
    except ValueError:  # 2026-02-31 has the right form, and a search from there would find "nothing"
        raise Failure(Category.VALIDATION, "From which day on should we look?", f"There is no day {since}.") from None
    # Step 4: Tell access failures from valid empty results: "no claims" is an answer, "not reached" is an error.
    #
    #   When the claims archive answers and holds no claims of Ines since 1 December, the empty list is the true answer, and Claude can tell her "there are no claims". When the archive can't be reached, nobody knows whether there are claims, and an empty list would be a wrong answer that looks exactly like the true one.
    #
    #   Good practice: Return "found nothing" as a normal result and "could not reach it" as an error, because Claude passes an empty list on as a true "there are none".
    #   Bad practice: Returning an empty list when the archive didn't answer: Claude tells the customer she has no claims, a wrong answer that looks just like the true one.
    #
    #   So an empty list goes back as a normal result, with isError false, and only an archive that didn't answer becomes a transient Failure that may be repeated: find_claims(customer_id, since) does it.
    try:
        # store.claims_of(customer_id) reads the archive; a list with no claim in it is still an answer.
        claims = [c for c in store.claims_of(customer_id) if c["date"] >= since]
    # A TimeoutError or ConnectionError means the archive never answered: an access failure, with is_retryable=True.
    except (TimeoutError, ConnectionError) as problem:
        raise Failure(Category.TRANSIENT, "We can't open your claims at the moment.", f"The claims archive: {problem}.",
                      is_retryable=True) from None
    # claims [] with total 0 is the valid empty result, and it goes back without an error.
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


def check_rules(customer_id: str, claim_id: str, amount: float) -> None:
    """Everything that has to be right before money moves. It returns when nothing speaks against the payout."""
    claim = store.CLAIMS.get(claim_id)
    if not claim or store.POLICIES[claim["policy_id"]] != customer_id:  # the same words for both: it says nothing about others
        raise Failure(Category.VALIDATION, f"We can't see a claim {claim_id} of yours. Could you check the number?",
                      f"{customer_id} has no claim {claim_id}. find_claims lists the ones there are.")
    cover = verify_claim_against_policy(claim_id)
    if not cover["is_covered"]:
        raise Failure(Category.BUSINESS, f"Your policy doesn't pay for {claim_id}: {cover['reason']}.",
                      f"{claim_id} is not covered. The policy says: {cover['source_quote']}",
                      suggested_alternatives=["explain the reason", "escalate_request, if the customer disagrees"])
    waiting = payouts.OPEN.get(claim_id)
    if waiting and waiting["amount"] != amount:
        raise Failure(Category.TRANSIENT, "The bank has not confirmed your payout yet.",
                      f"${waiting['amount']:,.2f} for {claim_id} may be out already. No other amount before the bank has confirmed it.")
    payable = amounts(claim_id)["payable"]
    if payable <= 0:
        raise Failure(Category.BUSINESS, f"{claim_id} is paid already.", f"{claim_id}: nothing is left to pay.")
    if amount > payable:
        raise Failure(Category.BUSINESS, f"For {claim_id} your policy pays ${payable:,.2f}, after the deductible and earlier payouts.",
                      f"Asked for ${amount:,.2f}, payable ${payable:,.2f}.", partial_results={"payable": payable},
                      suggested_alternatives=[f"send_payout with {payable:.2f} or less"])

    # Step 6: Give customer-friendly explanations for business rule violations, and say what is still possible.
    #
    #   The desk may pay one customer at most $500 a week, and Ines asks for $565 for TC-118. A rule says no, and no second try will change that. A bare "no" would leave Claude nothing true to tell her, so it might guess, or simply give up.
    #
    #   Good practice: Give a rule's "no" a plain sentence for the customer and the options still open, so Claude can offer what is possible instead of guessing or giving up.
    #   Bad practice: Sending a bare "not allowed" for a rule: Claude has nothing true to tell the customer, so it may make up a reason or retry a call that can't work.
    #
    #   So the error is a business error that is not retryable, its user_message explains the limit and offers $500 now or a manager for all of it, and partial_results and suggested_alternatives let the agent communicate appropriately: check_rules(customer_id, claim_id, amount) raises it.
    # payouts.this_week(customer_id, besides=claim_id) is what this customer got this week, a payout still waiting for the bank too, but not this claim's own one.
    had = payouts.this_week(customer_id, besides=claim_id)
    # What is left of WEEKLY_LIMIT ($500) this week, never below zero.
    left = max(0.0, round(WEEKLY_LIMIT - had, 2))
    # Over the limit: a Failure of Category.BUSINESS, so is_retryable keeps its default, False.
    if amount > left:
        # offer says what can go out now and when the rest can; partial_results gives the agent the amount, available_now.
        offer = (f": ${left:,.2f} now, the rest from next week" if left else
                 ", and you have had that this week. The next payout can go out next week")
        raise Failure(Category.BUSINESS,
                      f"We can pay ${WEEKLY_LIMIT:,.2f} a week{offer}, or a manager decides about all of it. What do you prefer?",
                      f"Weekly limit ${WEEKLY_LIMIT:,.2f}, this week so far ${had:,.2f}, asked for ${amount:,.2f}.",
                      partial_results={"available_now": left},
                      suggested_alternatives=[*([f"send_payout with {left:.2f}"] if left else []),
                                              "escalate_request, if the customer wants all of it now"])


HANDLERS = {"find_claims": find_claims, "send_payout": send_payout}


def run_tool(name: str, args: dict, customer_id: str) -> dict:
    # Step 3: Name the failure where it happens: transient errors, validation errors, business errors, permission errors.
    #
    #   Only the code that fails knows why, so that is where the category is chosen. A claim number "127" without "TC-" is a validation error: change the input. A locked account is a permission error: a specialist decides. $565 over the weekly limit is a business error: a rule says no. A bank that doesn't answer is a transient error: the same call may work later.
    #
    #   Good practice: Choose each error's category in the code where it fails, because only there is the cause known, and Claude can act only on the kind it is told.
    #   Bad practice: Guessing the kind later from the message text, or leaving it to Claude: a locked account can then look like a slow system and be retried, not sent to a person.
    #
    #   The checks run in order, the input's form, the account, the rules and last the bank, and the first one that fails raises its Failure: run_tool(name, args, customer_id) does the first two itself and hands the rest to the tool.
    # A tool that isn't in HANDLERS is a validation error: there is nothing to repeat.
    if name not in HANDLERS:
        raise Failure(Category.VALIDATION, "That can't be done here.", f"There is no tool {name}.")
    # input_problem(SCHEMAS[name], args) checks the input against the tool's schema, such as a claim number without "TC-".
    if problem := input_problem(SCHEMAS[name], args):
        raise Failure(Category.VALIDATION, "Could you check the claim number, the amount or the day?", problem)
    # A locked account is a permission error, raised before anything about a claim is read or paid.
    if payouts.ACCOUNTS.get(customer_id) != "active":
        raise Failure(Category.PERMISSION, "Your account is locked, and we have to check it first.",
                      f"Account {customer_id} is locked. Show nothing, pay nothing.")
    # Then HANDLERS[name](customer_id, **args) runs the tool: in send_payout(), check_rules() raises the business errors, and a silent bank a transient one.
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
