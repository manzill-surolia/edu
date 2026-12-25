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

    # __init__(): runs when the hook is made, with PayoutCap(log).
    #   def __init__(...)  Python runs it for each new PayoutCap object
    #   self               the new PayoutCap object
    #   log=quiet          where its log lines go; quiet writes them nowhere
    def __init__(self, log=quiet):
        # We keep the log function in the object, for __call__() below.
        self.log = log

    # __call__(): checks one pay_out call before the tool runs.
    #   def __call__(...)  Python runs it when the hook object is called
    #                      like a function: hook(event)
    #   self               the PayoutCap object
    #   event: dict        input: one pay_out call, with the call's input
    #                      under "tool_input"
    #   -> dict            returns a deny with its reason, or {} for
    #                      "no objection"
    def __call__(self, event: dict) -> dict:
        # We take the claim and the amount from the call's input.
        #   claim_id, amount = A, B  fills two names at once, in this order
        #   event["tool_input"]      the input of the call, a dict
        #   ["claim_id"]             the claim in it: "CL-311"
        #   ["amount"]               the dollars in it: 4200.0
        claim_id, amount = event["tool_input"]["claim_id"], event["tool_input"]["amount"]

        #   Good practice: enforce hard limits, such as a payment cap, in a PreToolUse hook that runs before the tool, because a rule in a prompt is followed most of the time, not always.

        #   Bad practice: writing "NEVER pay more than $2,500" in the prompt, as the old version did: $4,200 still went out, and a check after the tool came too late.

        # Step 5:

        # We add up what was already paid on this claim.
        #   for p in store.PAYMENTS       goes through every payout so far
        #   if p["claim_id"] == claim_id  keeps only this claim's payouts
        #   p["amount"]                   the dollars of each of them
        #   sum(...)                      adds them up; 0 if there are none
        paid = sum(p["amount"] for p in store.PAYMENTS if p["claim_id"] == claim_id)

        # The larger of two numbers, so a part payment can't slip under.
        #   store.claim(claim_id)  finds the claim by its number, as a dict
        #   ["amount"]             the claim's whole amount: 4200.0
        #   paid + amount          what would be paid once this call has run
        #   max(A, B)              the larger of the two
        total = max(store.claim(claim_id)["amount"], paid + amount)

        # If the total is over PAYOUT_CAP, we log the denial and return deny(reason).
        if total > PAYOUT_CAP:
            # We log that the payout is denied and the tool does not run.
            #   f"..."         a text; each { } is filled with a value
            #   {amount:,.2f}  the amount with commas and two decimals:
            #                  4,200.00
            self.log(f"[5] pay_out {claim_id} ${amount:,.2f}: DENIED, the tool does not run")

            # We return a deny with its reason: the tool does not run.
            #   deny(...)                   the answer "don't run this tool"
            #   f"..." "..."                two texts in a row make one text
            #   {total:,.2f}                the total, written 4,200.00
            #   {PAYOUT_CAP:,.2f}           the cap, written 2,500.00
            #   "Call hand_to_person, ..."  what the model can do instead
            return deny(f"{claim_id} comes to ${total:,.2f}, over the cap of ${PAYOUT_CAP:,.2f}. This call paid nothing. "
                        "Call hand_to_person, and don't pay a part.")

        # We log that the payout is not over the cap.
        #   f"..."         a text; each { } is filled with a value
        #   {amount:,.2f}  the amount with commas and two decimals: 1,260.00
        self.log(f"[5] pay_out {claim_id} ${amount:,.2f}: not over the cap, no objection")

        # We return {}: no objection, so the payout runs.
        return {}


class ReasonCheck:
    """PostToolUse on pay_out."""

    def __init__(self, log=quiet):
        self.log = log

    # __call__(): reads a payout's reason, after the tool has run.
    #   def __call__(...)  Python runs it when the hook object is called
    #                      like a function: hook(event)
    #   self               the ReasonCheck object
    #   event: dict        input: one pay_out call, with the call's input
    #                      under "tool_input"
    #   -> dict            returns {}: the result stays as it is
    def __call__(self, event: dict) -> dict:
        # We take the claim and the reason from the call's input.
        #   claim_id, reason = A, B  fills two names at once, in this order
        #   event["tool_input"]      the input of the call, a dict
        #   ["claim_id"]             the claim in it: "CL-309"
        #   ["reason"]               the reason the model wrote: "Approved."
        claim_id, reason = event["tool_input"]["claim_id"], event["tool_input"]["reason"]

        #   Good practice: leave fuzzy quality rules, like "give a clear reason", to the prompt, and send the misses to a person for review instead of blocking the work.

        #   Bad practice: using a blocking hook for a judgement call: money that is owed is held up, and a rough test like a word count decides what a person should.

        # Step 7:

        # A reason of fewer than four words counts as vague.
        #   reason.split()  cuts the text at its spaces: ["Approved."]
        #   len(...)        counts the words: 1
        #   < 4             True when there are fewer than four
        vague = len(reason.split()) < 4

        # If it is vague, store.review(claim_id, why) puts the claim on the review list, with the reason as it was written.
        if vague:
            store.review(claim_id, f"the reason only says \"{reason}\"")

        # We log the payout, its reason, and whether a person reads it again.
        #   f"..."                  a text; each { } is filled with a value
        #   \"{reason}\"            the reason as written, in quote marks
        #   A if vague else 'fine'  A, 'paid, and on the review list', when
        #                           the reason is vague
        self.log(f"[7] pay_out {claim_id}, reason \"{reason}\": {'paid, and on the review list' if vague else 'fine'}")

        # We return {}, which changes nothing: the result goes on to the model as it is.
        return {}
