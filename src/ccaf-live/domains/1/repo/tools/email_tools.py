"""
D1.4 · The seven tools of the email desk: one check, three look-ups, one plan, and two ways to end

The descriptions tell Claude the usual order. They only make it likely; workflow/gate.py makes it certain. No tool takes a
sender or a claim number: the desk adds both from the email, so a call can't name another customer's claim.
"""

from __future__ import annotations

from backend import accounts, store
from tools.claim_tools import fail, ok, schema

TEXT = {"type": "string"}

TOOLS = [
    {"name": "verify_customer",
     "description": "Check that the sender of this email holds the policy of its claim. Use it first: nothing else runs before "
                    "it has answered verified_status true. false comes with a reason: give the email to a person then.",
     "input_schema": schema(policy_id={"type": "string", "description": "As the email has it, for example P-22"})},
    {"name": "read_damage",
     "description": "Read the report on new damage to a claim that was already paid: what the photos show, the cause, and the "
                    "quote for the repair. For a concern of the kind damage.",
     "input_schema": schema()},
    {"name": "read_payments",
     "description": "Read the claim's invoice line by line: billed, paid, still to pay, and why. For a concern of the kind payment.",
     "input_schema": schema()},
    {"name": "read_account",
     "description": "Read what was booked on the customer's account this month, corrections included. For a concern of the kind "
                    "account.",
     "input_schema": schema()},
    {"name": "combine_findings",
     "description": "Combine what you found into one plan for the whole email, before anything is paid. Give one entry for every "
                    "concern on the list, also when nothing is to pay. Two concerns can ask for the same work: list it under one "
                    "of them only. The answer has the total and says whether you may pay it.",
     "input_schema": schema(findings={"type": "array", "items": schema(
         concern={"type": "integer", "description": "Its number on the list"},
         finding={"type": "string", "description": "What you found and what should happen, in one sentence"},
         pay={"type": "array", "items": TEXT, "description": "The work to pay, word for word as to_pay has it. Empty when none"})})},
    {"name": "pay_claim",
     "description": "Pay the total of the plan, once. Use it only when combine_findings has said that you may pay it.",
     "input_schema": schema(amount={"type": "number", "description": "The plan's total, in dollars"})},
    {"name": "hand_to_person",
     "description": "Give the email to a person who decides. They can't see this conversation, so they decide from what you "
                    "write here. The desk adds the customer, the claim, the findings and the amounts itself. Without a verified "
                    "sender both amounts are 0.",
     "input_schema": schema(root_cause={"type": "string", "description": "Why the customer had to write, in one sentence"},
                            recommended_min={"type": "number", "description": "The least that is right to pay, in dollars"},
                            recommended_max={"type": "number", "description": "The most, not above the plan's total"},
                            rationale={"type": "string", "description": "What speaks for each end of that range"})},
]


def call_tool(name: str, args: dict, *, sender: str, claim_id: str) -> dict:
    """Run a tool that reads or pays. The other two need the desk's own notes, so workflow/email_desk.py runs them."""
    try:
        if name == "verify_customer":
            return ok(accounts.identify(sender, args["policy_id"], claim_id))
        if name == "read_damage":
            return ok(accounts.damage_report(claim_id))
        if name == "read_payments":
            return ok(accounts.payments(claim_id))
        if name == "read_account":
            return ok(accounts.bookings(store.claim(claim_id)["customer_id"]))
        if name == "pay_claim":
            return ok(store.pay(claim_id, float(args["amount"])))
        return fail(f"no tool called {name}")
    except KeyError as missing:
        return fail(f"the input has no {missing}")
    except (LookupError, TypeError, ValueError) as problem:
        return fail(str(problem))
