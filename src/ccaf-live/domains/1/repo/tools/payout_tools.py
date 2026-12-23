"""
D1.5 · The five tools of the payout desk: three that read, one that pays, one that calls a person

Each of the first three passes on what its system answers, in that system's own format. No tool checks an amount or
converts a date: hooks/ does that around them, so a tool stays the same when a rule changes.
"""

from __future__ import annotations

from backend import raw_systems, store
from tools.claim_tools import CLAIM_ID, fail, ok, schema, text_in

POLICY_ID = {"type": "string", "description": "From get_claim, for example P-22"}

TOOLS = [
    {"name": "get_claim",
     "description": "Read a claim that waits for its payout: the policy number, what was damaged, the amount the customer paid "
                    "the shop, the day of the damage and the status. Use it first: the other tools need what it returns.",
     "input_schema": schema(claim_id=CLAIM_ID)},
    {"name": "get_policy",
     "description": "Read the day a policy started and its status. It needs only the policy number, so you can ask for it in "
                    "the same reply as get_last_payout.",
     "input_schema": schema(policy_id=POLICY_ID)},
    {"name": "get_last_payout",
     "description": "Read the last payout on a policy: the day, the status and the reference. null means that there was none.",
     "input_schema": schema(policy_id=POLICY_ID)},
    {"name": "pay_out",
     "description": "Pay the customer back for one claim, once. Use it last, when nothing speaks against the payout.",
     "input_schema": schema(claim_id=CLAIM_ID, amount={"type": "number", "description": "In dollars, from get_claim"},
                            reason={"type": "string", "description": "What was damaged and what was repaired, in one sentence"})},
    {"name": "hand_to_person",
     "description": "Give a claim to a person at the desk instead of paying it, with the reason.",
     "input_schema": schema(claim_id=CLAIM_ID, reason={"type": "string", "description": "What speaks against the payout, in one "
                            "sentence, with the dates, amounts and references a person needs"})},
]


def call_tool(name: str, args: dict) -> dict:
    try:
        if name == "get_claim":
            return ok(raw_systems.claim(args["claim_id"]))
        if name == "get_policy":
            return ok(raw_systems.policy(args["policy_id"]))
        if name == "get_last_payout":
            return ok(raw_systems.last_payout(args["policy_id"]))
        if name == "pay_out":
            return ok(store.pay(args["claim_id"], float(args["amount"]), reason=text_in(args, "reason")))
        if name == "hand_to_person":
            return ok(store.hand_over(args["claim_id"], text_in(args, "reason")))
        return fail(f"no tool called {name}")
    except KeyError as missing:
        return fail(f"the input has no {missing}")
    except (LookupError, TypeError, ValueError) as problem:
        return fail(str(problem))
