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
    # Step 1: See how every failure ends in the same two words.
    #   Why: the reason, known one line earlier, is thrown away here.
    #   - A slow bank, a rule and a locked account all look alike.
    #   - Even "no claims found" counts as a failure.
    try:
        data = run_tool(name, args, customer_id)
        if name == "find_claims" and not data["claims"]:
            raise LookupError("no rows")
        return ok(data)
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
