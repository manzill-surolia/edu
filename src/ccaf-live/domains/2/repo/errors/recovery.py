"""
What happens after an error: repeat, let Claude handle it, or hand over.

Recovery stands in front of the tools for one conversation.
  - It decides by errorCategory and isRetryable only; it never reads texts.
  - MOVES is the one list of what each category means.
  - The system prompt and the choice of the team both use it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from backend import payouts
from descriptions.lookups import input_problem, ok, read_result
from errors.failures import Category, Failure
from errors.payout_tools import SCHEMAS, call_tool

TRIES = 3  # the first call and two more


@dataclass(frozen=True)
class Move:
    team: str  # who takes over, when a person has to
    needs_person: bool  # nobody else can solve it, so it gets a ticket even when the model opens none
    for_claude: str  # the line in the system prompt


MOVES = {
    Category.TRANSIENT: Move(
        "payments team", True,
        "the call was already repeated for you. Use escalate_request, and don't say that the money is out or that it isn't."),
    Category.VALIDATION: Move(
        "claims team", False,
        "correct the input and call the tool again. If you can't know the right value, ask the customer for it."),
    Category.BUSINESS: Move(
        "claims manager", False,
        "explain the rule and offer what suggested_alternatives still allows. A person gets it only when the customer wants that."),
    Category.PERMISSION: Move(
        "security team", True,
        "use escalate_request at once. Offer no other way, and give away nothing about the claim."),
    Category.UNKNOWN: Move(
        "payments team", True,
        "use escalate_request at once."),
}
NO_ERROR = "claims team"  # who gets a request when there was no error, and the customer wants a person


def next_moves() -> str:
    """The part of the system prompt about errors."""
    return ("A tool that fails says why. user_message is written for the customer: pass on what it says. system_message is for you: "
            "keep it to yourself. Never repeat a failed call unchanged. What to do depends on errorCategory:\n"
            + "\n".join(f"- {category.value}: {move.for_claude}" for category, move in MOVES.items()))


def quiet(*_) -> None:
    pass


class Recovery:
    """The tools of one signed-in customer. call_tool() goes to run_agent(); close() ends every message."""

    def __init__(self, customer_id: str, *, log=quiet, wait=quiet):
        self.customer_id, self.log, self.wait = customer_id, log, wait  # with a real bank: wait=time.sleep
        self.final: dict[str, dict] = {}  # a call that can't work any more -> its error
        self.unsolved: dict[str, dict] = {}  # claim, or "none" -> its last error
        self.tickets: dict[str, dict] = {}  # claim, or "none" -> its ticket

    def call_tool(self, name: str, args: dict) -> dict:
        if name == "escalate_request":
            return self.escalate(args)
        call = name + json.dumps(args, sort_keys=True)
        if call in self.final:
            return self.final[call]  # the same call again: the same error, and the tool doesn't run

        result = self.repeat(name, args)
        about = str(args.get("claim_id", "none")) if isinstance(args, dict) else "none"
        if not result["isError"]:
            self.unsolved.pop(about, None)
            return result
        error = read_result(result)
        if error["errorCategory"] == Category.PERMISSION.value:
            about = "none"  # a locked account is about no single claim, so it is one ticket for all of them
        else:
            self.tickets.pop(about, None)  # a new error may need another team than the last one
        self.final[call], self.unsolved[about] = result, error
        return result

    #   Good practice: Retry in code only the errors marked retryable, a few times with growing waits, then give the model the last error and how many tries were made.

    #   Bad practice: Retrying every error: a wrong claim number or a weekly limit fails again each time, and a payment sent again without the same transfer key could pay twice.

    # repeat(): calls a tool up to 3 times, while its error is retryable.
    #   def repeat(...)  makes a function with this name
    #   self             the Recovery object it works on
    #   name: str        input: the tool's name, "send_payout"
    #   args: dict       input: what the model filled in for the tool,
    #                    {"claim_id": "TC-127", "amount": 90}
    #   -> dict          returns the tool's result; after three failed
    #                    tries, the last error
    def repeat(self, name: str, args: dict) -> dict:
        # Step 5:

        # We try at most TRIES times, counting attempt from 1 with range().
        #   range(1, TRIES + 1)  the numbers 1, 2, 3 (4 is left out)
        #   for attempt in ...   attempt is 1, then 2, then 3
        for attempt in range(1, TRIES + 1):
            # We call the tool through call_tool() of errors/payout_tools.py, for this customer.
            result = call_tool(name, args, self.customer_id)

            # If the result is an error (its isError flag is True), read_result() reads the error's fields from the JSON into the dict error.
            if result["isError"]:
                error = read_result(result)
            else:
                # If not, the call worked, and error is an empty dict.
                error = {}

            # We log every error, and a later try that worked, with the error's system_message or "worked".
            #   error or attempt > 1      an error, or a second or third try
            #   error.get(..., 'worked')  the error's text; 'worked' if none
            if error or attempt > 1:
                self.log(f"[5] {name}, try {attempt}: {error.get('system_message', 'worked')}")

            # A result, or an error that isn't retryable, goes back at once: asking again can't help.
            #   error.get("isRetryable")  True or False; None for {}
            #   not ...                   true unless the error says: repeat
            if not error.get("isRetryable"):
                return result

            # If another try is left, we wait; the transfer key stays the same, so the bank can't pay twice.
            if attempt < TRIES:
                # We log the category and how long we wait before the same call again.
                #   {error['errorCategory']}  the kind: "transient"
                #   {2 ** (attempt - 1)}      2 to the power of attempt - 1:
                #                             1 after try 1, 2 after try 2
                self.log(f"[5]   {error['errorCategory']}, isRetryable: wait {2 ** (attempt - 1)} s, same call again")

                # self.wait() waits 1 s, then 2 s (2 ** (attempt - 1)).
                self.wait(2 ** (attempt - 1))

        # After the last try we mark the error not retryable, add how many tries were made, and suggest escalate_request.
        #   error |= {...}                 writes three keys into error
        #   "isRetryable": False           no try is left: don't repeat
        #   f"{...} Tried {TRIES} times."  adds "Tried 3 times." to the text
        #   ["escalate_request"]           what the model can do instead
        error |= {"isRetryable": False, "system_message": f"{error['system_message']} Tried {TRIES} times.",
                  "suggested_alternatives": ["escalate_request"]}

        # We return that last error in the MCP shape, with isError True.
        #   {"content": [...], ...}  the result that goes back to the model
        #   json.dumps(error)        writes the dict as JSON text
        #   "isError": True          the flag that says: this tool failed
        return {"content": [{"type": "text", "text": json.dumps(error)}], "isError": True}

    def escalate(self, args: dict) -> dict:
        """Claude says which claim and why. Who gets it, and what exactly happened, comes from the errors."""
        if problem := input_problem(SCHEMAS["escalate_request"], args):
            return Failure(Category.VALIDATION, "What should our team know?", problem).as_result("escalate_request")
        about = next((key for key in (args["claim_id"], "none") if key in self.unsolved), args["claim_id"])
        ticket = self.open_ticket(about, args["claim_id"], args["note"])
        return ok({"ticket_id": ticket["ticket_id"], "team": ticket["team"]})

    #   Good practice: Route errors that need a person to the right team in code, by the error's category, with what happened on the ticket, so nobody has to read the whole chat.

    #   Bad practice: Sending every escalation to one shared queue, as the old desk does: each ticket waits until somebody reads the conversation to learn who should act.

    # open_ticket(): opens one ticket, with the team that the error needs.
    #   def open_ticket(...)  makes a function with this name
    #   self                  the Recovery object it works on
    #   about: str            input: the error's claim, "TC-118" or "none"
    #   claim_id: str         input: the claim number to write on the ticket
    #   note: str             input: a sentence for whoever takes over
    #   -> dict               returns the ticket: the new one, or the one
    #                         that was opened before
    def open_ticket(self, about: str, claim_id: str, note: str) -> dict:
        # Step 7:

        # We take the last unsolved error about this claim from self.unsolved, or an empty dict when there is none.
        error = self.unsolved.get(about, {})

        # If there is an error, its category picks the team from MOVES: the team the routing table lists for that kind of failure.
        #   error["errorCategory"]  the kind as a text: "business"
        #   Category(...)           turns that text into Category.BUSINESS
        #   MOVES[...]              the Move that is listed for that kind
        #   .team                   its team: "claims manager"
        if error:
            team = MOVES[Category(error["errorCategory"])].team
        else:
            # If not, there is no error to route by, so NO_ERROR (the claims team) gets the request.
            team = NO_ERROR

        # If the claim has no ticket yet, payouts.open_ticket() gets the category, what happened and the attempted action, so nobody has to read the conversation.
        #   about not in self.tickets   true when it has no ticket yet
        #   payouts.open_ticket(...)    stores a ticket and gives it back
        #   team=team, customer_id=...  named arguments: the ticket's fields
        #   category=error.get(...)     the kind, or "no error" without one
        #   what_happened=...           the error's system_message, or ""
        #   attempted_action=...        the call that was tried, or ""
        #   self.tickets[about] = ...   keeps the ticket under the claim
        if about not in self.tickets:
            self.tickets[about] = payouts.open_ticket(
                team=team, customer_id=self.customer_id, claim_id=claim_id, category=error.get("errorCategory", "no error"),
                what_happened=error.get("system_message", ""), attempted_action=error.get("attempted_action", ""), note=note)

        # We return the claim's ticket, the new one or the one it already had.
        return self.tickets[about]

    def close(self, finished: bool) -> None:
        """After every message: what only a person can solve has a ticket, whatever Claude did about it."""
        for about, error in self.unsolved.items():
            if MOVES[Category(error["errorCategory"])].needs_person and about not in self.tickets:
                self.open_ticket(about, about, "The agent opened no ticket. The customer may not know about it.")
        if not finished:
            self.open_ticket("no answer", "none", "The agent ended without an answer to the customer.")
