"""
D1.5 · Two rules for a payout: one that must hold every time, and one that may bend

The cap is a number, and a payout above it is wrong every time: a PreToolUse hook denies it. How good a reason is has no
sharp line: the prompt asks for a good one, and a PostToolUse hook puts a poor one on a person's list. Nobody has to wait.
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
        # Step 5: Look at the amount before the money goes out, on every pay_out call, whatever Claude has read
        # or thinks. The whole claim counts, and earlier payouts too: a part of it would pass otherwise.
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
        # Step 7: A poor reason stops nothing: the payout is right, only its text is thin. So the hook runs after
        # the tool and asks a person to read it again. Counting words is a rough test, good enough for a list.
        vague = len(reason.split()) < 4
        if vague:
            store.review(claim_id, f"the reason only says \"{reason}\"")
        self.log(f"[7] pay_out {claim_id}, reason \"{reason}\": {'paid, and on the review list' if vague else 'fine'}")
        return {}
