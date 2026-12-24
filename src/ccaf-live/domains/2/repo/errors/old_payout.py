"""
The payout desk as it was: the same tools, one error for everything.

Kept to compare with errors/recovery.py on the same requests.
  - Nothing else uses it.
  - The tools do the same work and keep to the same rules.
  - Only what comes back after a failure differs, and what it allows.
"""

from __future__ import annotations

from backend import payouts
from descriptions.lookups import fail, ok
from errors.payout_tools import run_tool


def old_call_tool(name: str, args: dict, customer_id: str) -> dict:
    # Step 1: The old way: uniform error responses, a generic "Operation failed" for every failure.
    #
    #   Inside the tool the reason is known: the bank is slow, $565 is over the weekly limit of $500, the account is locked. But every failure leaves as the same "Operation failed", so the agent can't make appropriate recovery decisions: it can't tell a call worth repeating from a rule to explain, or from an account that a person must check. Even "no claims since 1 December", a true answer, comes back as a failure.
    #
    #   Good practice: Have every tool failure say what went wrong and what can help, because Claude decides to retry, explain or escalate only from what the tool sends back.
    #   Bad practice: Catching every exception and sending "Operation failed", as old_call_tool does: Claude can't tell a slow bank from a rule, and "no claims" looks like a failure.
    #
    #   There is no fix in this step: it only shows the problem, and Steps 2 to 7 are the fix. old_call_tool(name, args, customer_id) runs the same tools and answers any failure with fail("Operation failed").
    try:
        # run_tool(name, args, customer_id) is the same code as the new desk's, and its Failure says exactly what went wrong.
        data = run_tool(name, args, customer_id)
        # A list without claims is raised as an error, so a true answer becomes a failure too.
        if name == "find_claims" and not data["claims"]:
            raise LookupError("no rows")
        return ok(data)
    # Whatever was raised, the reason is dropped here, and the agent reads only "Operation failed".
    except Exception:  # WRONG on purpose
        return fail("Operation failed")


class OldDesk:
    """The tools of one signed-in customer, as they were."""

    def __init__(self, customer_id: str):
        self.customer_id = customer_id

    def call_tool(self, name: str, args: dict) -> dict:
        if name != "escalate_request":
            return old_call_tool(name, args, self.customer_id)
        ticket = payouts.open_ticket(team="claims team", customer_id=self.customer_id, note=str(args))  # one queue for all of them
        return ok({"ticket_id": ticket["ticket_id"], "team": ticket["team"]})

    def close(self, finished: bool) -> None:
        """Nothing in the old errors says who needs a person."""
