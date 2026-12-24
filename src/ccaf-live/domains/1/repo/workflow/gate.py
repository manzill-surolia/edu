"""
The gate around the desk's tools: a call runs only after its steps.

It wraps call_tool, where run_agent() runs every tool: no call gets past.
  - why_closed() is the whole workflow, from top to bottom.
  - In the Agent SDK it is a PreToolUse hook; record() a PostToolUse one.
"""

from __future__ import annotations

from loop.agent_loop import quiet
from tools.claim_tools import fail, read_result
from workflow.concerns import LOOK_UPS, EmailCase


class Gate:
    """The gate of one email. `run_tool(name, args)` runs a call that may pass."""

    def __init__(self, case: EmailCase, run_tool, log=quiet):
        self.case, self.run_tool, self.log = case, run_tool, log

    #   Good practice: enforce a required order of tool calls in code that checks every call before it runs, because a prompt's "ALWAYS do X first" only makes it likely.

    #   Bad practice: relying on the prompt alone for the order, as the first old version did: an unknown sender asked for $250, and the payment ran with no check at all.

    def call_tool(self, name: str, args: dict) -> dict:
        # Step 2:

        if reason := self.why_closed(name, args):
            # The blocked call is noted in case.calls, so the record shows that it was asked for and stopped.
            self.case.calls.append(f"{name} (blocked)")
            self.log(f"[2] {name} BLOCKED: {reason.partition('. ')[0]}")
            # fail(reason) goes back to Claude as the tool's result, so it learns what to do first; the tool never runs.
            return fail(reason)

        result = self.run_tool(name, args)
        self.case.calls.append(name)
        if not result["isError"]:
            self.record(name, read_result(result["content"]))
        return result

    def why_closed(self, name: str, args: dict) -> str:
        """What is missing before this call may run, and what to do about it. '' when the way is open."""
        case = self.case
        if case.settled:  # paid or handed over, once
            return f"This email is settled: {case.settled}. Only the answer to the customer is left."
        if name == "verify_customer":
            return ""
        if not case.checked:
            return "The sender is not verified. Call verify_customer first, with the policy number in the email."
        if not case.customer:  # the check was made and failed: only a person can go on from here
            return "" if name == "hand_to_person" else (
                f"The sender is not verified: {case.not_verified}. Nothing can be read or paid for this email. Use hand_to_person.")
        if name in LOOK_UPS.values():
            return ""
        if left := case.still_to_read():
            return f"Not every concern was looked into. Call {', '.join(left)} first."
        if name == "combine_findings":
            return ""
        if not case.plan:
            return "The findings are not combined. Call combine_findings with one entry for every concern first."
        if name == "hand_to_person":
            return ""

        total = case.plan["total"]  # what is left is pay_claim
        if case.plan["why_a_person"]:
            return f"A person must decide: {case.plan['why_a_person']}. Use hand_to_person. Don't pay a part of it."
        if args.get("amount") != total:
            return f"The plan's total is ${total:,.2f}. Pay exactly that, or nothing when it is $0.00."
        return "" if total else "The plan has nothing to pay. Answer the customer."

    def record(self, name: str, data: dict) -> None:
        """What a tool's result changes for the calls after it."""
        case = self.case
        if name == "verify_customer":
            #   Good practice: open the next step only from the check's own result (verified true), never from Claude's words or from the check merely having been called.

            #   Bad practice: opening the gate once verify_customer was called: a check that failed still lets an unverified sender's request through to payment.

            # Step 3:

            case.checked = True
            # Only verified_status true, read from the tool's result, sets case.customer and opens the next steps.
            if data.get("verified_status") is True:
                case.customer = data
            # Otherwise the check's reason is kept, and why_closed() then allows hand_to_person only.
            case.not_verified = "" if case.customer else data.get("reason", "the check gave no reason")
            self.log(f"[3] verified_status {str(data.get('verified_status')).lower()}: "
                     + (f"{case.customer['customer_id']} {case.customer['name']}" if case.customer else case.not_verified))
        # A look-up's result goes into case.looked_up, the record that combine(case, findings) takes the amounts from.
        elif name in LOOK_UPS.values():
            case.looked_up[name] = data
        # A payment or a hand-over settles the email, so the gate lets no second one through.
        elif name in ("pay_claim", "hand_to_person"):
            case.settled = f"paid, {data['payment_id']}" if name == "pay_claim" else f"with a person, {data['handover_id']}"
