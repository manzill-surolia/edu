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

    # We define __call__(): Python runs it when the hook object is called like a function, with the event of one pay_out call, before the tool runs; it returns (-> dict) a deny or {}.
    def __call__(self, event: dict) -> dict:
        # We take the claim and the amount from the call's input (event["tool_input"]).
        claim_id, amount = event["tool_input"]["claim_id"], event["tool_input"]["amount"]

        #   Good practice: enforce hard limits, such as a payment cap, in a PreToolUse hook that runs before the tool, because a rule in a prompt is followed most of the time, not always.

        #   Bad practice: writing "NEVER pay more than $2,500" in the prompt, as the old version did: $4,200 still went out, and a check after the tool came too late.

        # Step 5:

        # We add up with sum() what store.PAYMENTS has already paid on this claim.
        paid = sum(p["amount"] for p in store.PAYMENTS if p["claim_id"] == claim_id)

        # We take with max() the larger of the claim's amount and what would be paid with this call, so a part payment can't slip under.
        total = max(store.claim(claim_id)["amount"], paid + amount)

        # If the total is over PAYOUT_CAP, we log the denial and return deny(reason).
        if total > PAYOUT_CAP:
            # We log that the payout is denied and the tool does not run.
            self.log(f"[5] pay_out {claim_id} ${amount:,.2f}: DENIED, the tool does not run")

            # We return deny(reason): the tool must not run, and the reason says nothing was paid and names what to do instead.
            return deny(f"{claim_id} comes to ${total:,.2f}, over the cap of ${PAYOUT_CAP:,.2f}. This call paid nothing. "
                        "Call hand_to_person, and don't pay a part.")

        # We log that the payout is not over the cap.
        self.log(f"[5] pay_out {claim_id} ${amount:,.2f}: not over the cap, no objection")

        # We return {}: no objection, so the payout runs.
        return {}


class ReasonCheck:
    """PostToolUse on pay_out."""

    def __init__(self, log=quiet):
        self.log = log

    # We define __call__(): Python runs it when the hook object is called like a function, with the event of one pay_out call after the tool has run; it returns (-> dict) {}.
    def __call__(self, event: dict) -> dict:
        # We take the claim and the reason from the call's input (event["tool_input"]).
        claim_id, reason = event["tool_input"]["claim_id"], event["tool_input"]["reason"]

        #   Good practice: leave fuzzy quality rules, like "give a clear reason", to the prompt, and send the misses to a person for review instead of blocking the work.

        #   Bad practice: using a blocking hook for a judgement call: money that is owed is held up, and a rough test like a word count decides what a person should.

        # Step 7:

        # We call a reason vague when it has fewer than four words (split() cuts the text at the spaces).
        vague = len(reason.split()) < 4

        # If it is vague, store.review(claim_id, why) puts the claim on the review list, with the reason as it was written.
        if vague:
            store.review(claim_id, f"the reason only says \"{reason}\"")

        # We log the payout and its reason, and with `if ... else` whether it went on the review list.
        self.log(f"[7] pay_out {claim_id}, reason \"{reason}\": {'paid, and on the review list' if vague else 'fine'}")

        # We return {}, which changes nothing: the result goes on to the model as it is.
        return {}
