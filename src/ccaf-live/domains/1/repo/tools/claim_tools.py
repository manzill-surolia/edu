"""
The six tools of the claims desk: what Claude reads, and the code behind.

The descriptions do the work of a fixed order of steps in code.
  - Each says when the tool fits, when to skip it, what its answer means.
  - So Claude picks the next tool for the claim in front of it.
"""

from __future__ import annotations

import json

from backend import store


def schema(**fields: dict) -> dict:
    """An input schema in which every field is required and no other field is allowed."""
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


CLAIM_ID = {"type": "string", "description": "As the desk wrote it, for example CL-301"}
AMOUNT = {"type": "number", "description": "In dollars, from read_claim"}

TOOLS = [
    {"name": "read_claim",
     "description": "Read one new claim: the customer, the policy number, the kind of damage, and the repair invoice's "
                    "shop, amount and date. Use it first: every other tool needs something it returns.",
     "input_schema": schema(claim_id=CLAIM_ID)},

    # Step 6: Leave model-driven decision-making to Claude: each description says when to use the tool and when to skip it.
    #
    #   There are two ways to choose the next tool. With pre-configured decision trees or tool sequences, code always calls read, check, pay: the old fixed_order pays CL-302 although its policy isn't on file. With model-driven decision-making, Claude reasons about which tool to call next from the claim in front of it: CL-304 is only $140, so it skips check_policy.
    #
    #   Good practice: write in each tool's description when to use it, when to skip it and what its answer means, because Claude chooses the next tool from those words.
    #   Bad practice: hard-coding the order of tools, like fixed_order's read, check, pay: no step can react to an answer, so it pays a claim whose policy isn't on file.
    #
    #   So the code holds no order of tools; each description says when the tool fits, when to skip it and what its answer means, and run_agent(client, request, system, tools, call_tool) sends TOOLS with every request.
    {"name": "check_policy",
     # The description is the rule: after read_claim for $250 or more, skipped below that, and on_file false means hand_to_person.
     "description": "Check a claim against the customer's policy: is this damage covered, up to which amount, and which "
                    "fund pays? Use it after read_claim for every claim of $250 or more. Skip it for a smaller claim: "
                    "the desk pays those without a check. on_file false means that the policy could not be checked, so "
                    "the claim can't be paid: use hand_to_person.",
     # schema(**fields) makes policy_id, damage and amount required; call_tool(name, args) runs whichever tool Claude picks.
     "input_schema": schema(policy_id={"type": "string"}, damage={"type": "string", "description": "From read_claim"}, amount=AMOUNT)},

    {"name": "check_fund",
     "description": "See whether a fund is open or on hold. Use it when check_policy names the storm fund. It can be on "
                    "hold after a big storm, and then a payment needs a named approver: use get_approver.",
     "input_schema": schema(fund={"type": "string", "enum": ["general", "storm"]})},

    {"name": "get_approver",
     "description": "Get the person who may approve a payment from a fund on hold, and the approval's reference. Use it "
                    "only after check_fund has said that the fund is on hold.",
     "input_schema": schema(fund={"type": "string", "enum": ["general", "storm"]})},

    {"name": "route_for_payment",
     "description": "Send one claim to payment, once. Use it last. tier is standard, or exception when the fund is on "
                    "hold: then approved_by is the name from get_approver. Not for a claim whose policy isn't on file, "
                    "doesn't cover the damage or has a lower limit: use hand_to_person for those.",
     "input_schema": schema(claim_id=CLAIM_ID, amount=AMOUNT, tier={"type": "string", "enum": ["standard", "exception"]},
                            approved_by={"type": ["string", "null"], "description": "Only for tier exception, else null"})},

    {"name": "hand_to_person",
     "description": "Give a claim to a person at the desk, with the reason. Use it instead of route_for_payment when the "
                    "claim can't be paid: the policy isn't on file, the damage isn't covered, or the amount is above the "
                    "limit.",
     "input_schema": schema(claim_id=CLAIM_ID, reason={"type": "string", "description": "What is missing or wrong, in one sentence"})},
]


def ok(data: dict) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(data)}], "isError": False}


def fail(message: str) -> dict:
    return {"content": [{"type": "text", "text": json.dumps({"error": message})}], "isError": True}


def read_result(content) -> dict:
    """The JSON object inside a tool result's content. {} when it holds plain text or nothing."""
    try:
        data = json.loads(content[0]["text"]) if content else {}
    except (KeyError, TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def text_in(args: dict, name: str) -> str:
    """A text from the input. Left out, null, blank or not a text, it counts as missing, and the call fails."""
    value = args.get(name)
    if not isinstance(value, str) or not value.strip():
        raise KeyError(name)
    return value.strip()


def call_tool(name: str, args: dict) -> dict:
    """Run one tool. Always returns {"content": [...], "isError": bool}; a failure is a result too, so Claude can react."""
    try:
        if name == "read_claim":
            return ok(store.claim(args["claim_id"]))
        if name == "check_policy":
            return ok(store.check_policy(text_in(args, "policy_id"), text_in(args, "damage"), float(args["amount"])))
        if name == "check_fund":
            return ok(store.fund(args["fund"]))
        if name == "get_approver":
            return ok(store.approver(args["fund"]))
        if name == "route_for_payment":
            return ok(store.pay(args["claim_id"], float(args["amount"]), text_in(args, "tier"), args.get("approved_by")))
        if name == "hand_to_person":
            return ok(store.hand_over(args["claim_id"], text_in(args, "reason")))
        return fail(f"no tool called {name}")
    except KeyError as missing:
        return fail(f"the input has no {missing}")
    except (LookupError, TypeError, ValueError) as problem:
        return fail(str(problem))
