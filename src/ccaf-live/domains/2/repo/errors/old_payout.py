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


#   Good practice: Have every tool failure say what went wrong and what can help, because the model decides to retry, explain or escalate only from what the tool sends back.

#   Bad practice: Catching every exception and sending "Operation failed", as old_call_tool does: the model can't tell a slow bank from a rule, and "no claims" looks like a failure.

# old_call_tool(): runs one tool the old way, with one error for everything.
#   def old_call_tool(...)  makes a function with this name
#   name: str               input: the tool's name, "send_payout"
#   args: dict              input: what the model filled in for the tool,
#                           {"claim_id": "TC-118", "amount": 565}
#   customer_id: str        input: the signed-in customer, "C-41"
#   -> dict                 returns a tool result: the data, or the error
def old_call_tool(name: str, args: dict, customer_id: str) -> dict:
    # Step 1:

    # We try the lines below; if one of them raises an error, Python jumps to the except at the end.
    try:
        # run_tool(name, args, customer_id) is the same code as the new desk's, and its Failure says exactly what went wrong.
        data = run_tool(name, args, customer_id)

        # A list without claims is raised as an error, so a true answer becomes a failure too.
        #   name == "find_claims"   only for the tool that lists the claims
        #   not data["claims"]      true when the list of claims is empty
        #   raise LookupError(...)  stops here with an error of our own
        if name == "find_claims" and not data["claims"]:
            raise LookupError("no rows")

        # If nothing was raised, ok(data) wraps the tool's data as a tool result without an error.
        return ok(data)

    # Whatever was raised, the reason is dropped here, and the agent reads only "Operation failed".
    #   except Exception          catches every error, whatever its kind
    #   fail("Operation failed")  an error result with only this text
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
