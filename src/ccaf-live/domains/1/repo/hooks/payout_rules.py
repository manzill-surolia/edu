"""
Two rules for a payout: one that must hold every time, one that may bend.

The cap is a number; a payout above it is always wrong.
  - So a PreToolUse hook denies it.
How good a reason is has no sharp line.
  - The prompt asks for a good one.
  - A PostToolUse hook puts a poor one on a person's list. Nobody waits.
"""

from __future__ import annotations

from backend import store
from loop.agent_loop import quiet

PAYOUT_CAP = 2500.00  # dollars for one claim without a person


def deny(reason: str) -> dict:
    """The Agent SDK's answer format for "don't run this tool"."""
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


class PayoutCap:
    """PreToolUse on pay_out."""

    def __init__(self, log=quiet):
        self.log = log

    def __call__(self, event: dict) -> dict:
        claim_id, amount = event["tool_input"]["claim_id"], event["tool_input"]["amount"]
        # Step 5: Check the amount before the money goes out, on every pay_out.
        #   Why: what Claude has read or thinks must not move the cap.
        #   - The whole claim counts, earlier payouts too.
        #   - Else paying a part of it would pass.
        paid = sum(p["amount"] for p in store.PAYMENTS if p["claim_id"] == claim_id)
        total = max(store.claim(claim_id)["amount"], paid + amount)
        if total > PAYOUT_CAP:
            self.log(f"[5] pay_out {claim_id} ${amount:,.2f}: DENIED, the tool does not run")
            return deny(f"{claim_id} comes to ${total:,.2f}, over the cap of ${PAYOUT_CAP:,.2f}. This call paid nothing. "
                        "Call hand_to_person, and don't pay a part.")
        self.log(f"[5] pay_out {claim_id} ${amount:,.2f}: not over the cap, no objection")
        return {}


class ReasonCheck:
    """PostToolUse on pay_out."""

    def __init__(self, log=quiet):
        self.log = log

    def __call__(self, event: dict) -> dict:
        claim_id, reason = event["tool_input"]["claim_id"], event["tool_input"]["reason"]
        # Step 7: Put a payout with a poor reason on a person's review list.
        #   Why: the payout is right, only its text is thin, so nothing is stopped.
        #   - The hook runs after the tool.
        #   - Counting words is a rough test, good enough for a list.
        vague = len(reason.split()) < 4
        if vague:
            store.review(claim_id, f"the reason only says \"{reason}\"")
        self.log(f"[7] pay_out {claim_id}, reason \"{reason}\": {'paid, and on the review list' if vague else 'fine'}")
        return {}
