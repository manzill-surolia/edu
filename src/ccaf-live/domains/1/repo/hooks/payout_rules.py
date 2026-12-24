"""
Two rules for a payout: one that must hold every time, one that may bend.

The cap is a number; a payout above it is always wrong.
  - So a PreToolUse hook denies it.
How good a reason is has no sharp line.
  - The prompt asks for a good one.
  - A PostToolUse hook puts a poor one on a person's list. Nobody waits.
That is the line between using hooks for deterministic guarantees (the
cap) and relying on prompt instructions for probabilistic compliance
(the reason).
"""

from __future__ import annotations

from backend import store
from loop.agent_loop import quiet

PAYOUT_CAP = 2500.00  # dollars for one claim without a person


def deny(reason: str) -> dict:
    """The Agent SDK's answer format for "don't run this tool"."""
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


# The deterministic guarantee: a PreToolUse hook that denies any pay_out over PAYOUT_CAP.
# Listed in desk_hooks() of hooks/payout_desk.py: Hook("PreToolUse", "pay_out", ..., PayoutCap(log)).
# In Claude Code: a PreToolUse hook that returns permissionDecision "deny" (HookMatcher in the SDK).
class PayoutCap:
    """PreToolUse on pay_out."""

    def __init__(self, log=quiet):
        self.log = log

    def __call__(self, event: dict) -> dict:
        claim_id, amount = event["tool_input"]["claim_id"], event["tool_input"]["amount"]
        # Step 5: Intercept outgoing tool calls to enforce compliance rules: check every pay_out before money moves.
        #
        #   No claim gets more than $2,500 without a person. The old prompt said so too, "NEVER pay more than $2,500", and CL-311 was still paid $4,200; a check after the tool ran only flagged it once the money had gone. The check must also count the whole claim, earlier payouts too, or paying it in parts would pass.
        #
        #   Good practice: enforce hard limits, such as a payment cap, in a PreToolUse hook that runs before the tool, because a rule in a prompt is followed most of the time, not always.
        #   Bad practice: writing "NEVER pay more than $2,500" in the prompt, as the old version did: $4,200 still went out, and a check after the tool came too late.
        #
        #   So PayoutCap runs before every pay_out, adds what the claim was paid already, and denies the call when the total is over PAYOUT_CAP: its __call__(event) returns deny(reason), or {} for no objection.
        # paid adds up every earlier payout of this claim in store.PAYMENTS.
        paid = sum(p["amount"] for p in store.PAYMENTS if p["claim_id"] == claim_id)
        # total is the larger of the claim's amount and what would be paid with this call, so a part payment can't slip under.
        total = max(store.claim(claim_id)["amount"], paid + amount)
        # Over PAYOUT_CAP, deny(reason) says that the tool must not run, and the reason names what to do instead.
        if total > PAYOUT_CAP:
            self.log(f"[5] pay_out {claim_id} ${amount:,.2f}: DENIED, the tool does not run")
            return deny(f"{claim_id} comes to ${total:,.2f}, over the cap of ${PAYOUT_CAP:,.2f}. This call paid nothing. "
                        "Call hand_to_person, and don't pay a part.")
        # {} means no objection, and the payout runs.
        self.log(f"[5] pay_out {claim_id} ${amount:,.2f}: not over the cap, no objection")
        return {}


class ReasonCheck:
    """PostToolUse on pay_out."""

    def __init__(self, log=quiet):
        self.log = log

    def __call__(self, event: dict) -> dict:
        claim_id, reason = event["tool_input"]["claim_id"], event["tool_input"]["reason"]
        # Step 7: Leave the reason to probabilistic compliance: a poor one goes on a review list, and nothing is stopped.
        #
        #   How good a payout's reason is has no sharp line, so the prompt asks for a good one, and Claude follows it most of the time, not always. CL-309's payout is right; only its reason, "Approved.", is thin. Stopping it would hold up money that is owed, so a person reads the reason once more instead.
        #
        #   Good practice: leave fuzzy quality rules, like "give a clear reason", to the prompt, and send the misses to a person for review instead of blocking the work.
        #   Bad practice: using a blocking hook for a judgement call: money that is owed is held up, and a rough test like a word count decides what a person should.
        #
        #   So a PostToolUse hook on pay_out runs after the money has gone out, and a reason of fewer than four words goes on the review list: __call__(event) of ReasonCheck does it.
        # Counting words is a rough test, but good enough to choose what a person reads again.
        vague = len(reason.split()) < 4
        # store.review(claim_id, why) puts the claim on the review list, with the reason as it was written.
        if vague:
            store.review(claim_id, f"the reason only says \"{reason}\"")
        self.log(f"[7] pay_out {claim_id}, reason \"{reason}\": {'paid, and on the review list' if vague else 'fine'}")
        # {} changes nothing: the result goes on to Claude as it is.
        return {}
