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
    needs_person: bool  # nobody else can solve it, so it gets a ticket even when Claude opens none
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

    def repeat(self, name: str, args: dict) -> dict:
        # Step 5: Do local error recovery for transient failures: repeat only retryable errors, up to three times.
        #
        #   There are retryable and non-retryable errors. A bank that gave no answer may answer a moment later, but a wrong claim number or a weekly limit stays the same however often we ask, and repeating a payment is a risk. Because every error says isRetryable, returning structured metadata prevents wasted retry attempts.
        #
        #   Good practice: Retry in code only the errors marked retryable, a few times with growing waits, then give Claude the last error and how many tries were made.
        #   Bad practice: Retrying every error: a wrong claim number or a weekly limit fails again each time, and a payment sent again without the same transfer key could pay twice.
        #
        #   So code repeats only a call whose error says isRetryable, after 1 s and then 2 s, and after the third failure only the final error goes up to Claude, with what was attempted and "Tried 3 times": Recovery.repeat(name, args) does it.
        # Up to TRIES (3) calls of call_tool(name, args, customer_id), the very same call each time.
        for attempt in range(1, TRIES + 1):
            result = call_tool(name, args, self.customer_id)
            error = read_result(result) if result["isError"] else {}
            if error or attempt > 1:
                self.log(f"[5] {name}, try {attempt}: {error.get('system_message', 'worked')}")
            # A result, or an error that isn't retryable, goes back at once: asking again can't help.
            if not error.get("isRetryable"):
                return result
            # self.wait() waits 1 s, then 2 s; the transfer key stays the same, so the bank can't pay twice.
            if attempt < TRIES:
                self.log(f"[5]   {error['errorCategory']}, isRetryable: wait {2 ** (attempt - 1)} s, same call again")
                self.wait(2 ** (attempt - 1))

        error |= {"isRetryable": False, "system_message": f"{error['system_message']} Tried {TRIES} times.",
                  "suggested_alternatives": ["escalate_request"]}
        return {"content": [{"type": "text", "text": json.dumps(error)}], "isError": True}

    def escalate(self, args: dict) -> dict:
        """Claude says which claim and why. Who gets it, and what exactly happened, comes from the errors."""
        if problem := input_problem(SCHEMAS["escalate_request"], args):
            return Failure(Category.VALIDATION, "What should our team know?", problem).as_result("escalate_request")
        about = next((key for key in (args["claim_id"], "none") if key in self.unsolved), args["claim_id"])
        ticket = self.open_ticket(about, args["claim_id"], args["note"])
        return ok({"ticket_id": ticket["ticket_id"], "team": ticket["team"]})

    def open_ticket(self, about: str, claim_id: str, note: str) -> dict:
        # Step 7: Hand errors that cannot be resolved locally to the team that can solve them.
        #
        #   Some errors no second try and no new input can fix: a locked account needs the security team, a customer who wants more than the weekly limit needs a claims manager, a bank that stayed silent three times needs the payments team. In one shared queue, each would wait until somebody read the whole conversation to learn what happened.
        #
        #   Good practice: Route errors that need a person to the right team in code, by the error's category, with what happened on the ticket, so nobody has to read the whole chat.
        #   Bad practice: Sending every escalation to one shared queue, as the old desk does: each ticket waits until somebody reads the conversation to learn who should act.
        #
        #   So the error's category picks the team in code, from MOVES, and the ticket carries the error's facts: open_ticket(about, claim_id, note) opens one ticket per claim.
        # self.unsolved holds the last error about this claim, or about none, as Recovery.call_tool() kept it.
        error = self.unsolved.get(about, {})
        # MOVES[category].team picks the team; with no error, NO_ERROR (the claims team) gets the request.
        team = MOVES[Category(error["errorCategory"])].team if error else NO_ERROR
        # payouts.open_ticket(...) gets the category, what happened and the attempted action, so nobody has to read the conversation.
        if about not in self.tickets:
            self.tickets[about] = payouts.open_ticket(
                team=team, customer_id=self.customer_id, claim_id=claim_id, category=error.get("errorCategory", "no error"),
                what_happened=error.get("system_message", ""), attempted_action=error.get("attempted_action", ""), note=note)
        return self.tickets[about]

    def close(self, finished: bool) -> None:
        """After every message: what only a person can solve has a ticket, whatever Claude did about it."""
        for about, error in self.unsolved.items():
            if MOVES[Category(error["errorCategory"])].needs_person and about not in self.tickets:
                self.open_ticket(about, about, "The agent opened no ticket. The customer may not know about it.")
        if not finished:
            self.open_ticket("no answer", "none", "The agent ended without an answer to the customer.")
