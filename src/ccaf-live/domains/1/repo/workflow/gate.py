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

    # call_tool(): checks every call against the workflow before it runs.
    #   def call_tool(...)  makes a function with this name
    #   self                the Gate object it works on
    #   name: str           input: the tool's name, "pay_claim"
    #   args: dict          input: what the model gave it: {"amount": 250}
    #   -> dict             returns a tool result: the tool's own, or the
    #                       reason why the call was blocked
    def call_tool(self, name: str, args: dict) -> dict:
        # Step 2:

        # We ask self.why_closed(name, args) what is missing before this call; it gives "" when nothing is.
        reason = self.why_closed(name, args)

        # If something is missing (the text is not empty), we block the call.
        if reason:
            # We note the blocked call in case.calls, so the record shows that it was asked for and stopped.
            self.case.calls.append(f"{name} (blocked)")

            # We log the block, with the first sentence of the reason.
            #   reason.partition('. ')  cuts the text at the first ". "
            #   [0]                     what stands before it: a sentence
            self.log(f"[2] {name} BLOCKED: {reason.partition('. ')[0]}")

            # We return fail(reason) as the tool's result, so the model learns what to do first; the tool never runs.
            return fail(reason)

        # The way is open, so we run the tool with self.run_tool(name, args).
        result = self.run_tool(name, args)

        # We note the call in case.calls.
        self.case.calls.append(name)

        # If the tool worked, record() notes what its result changes.
        #   not result["isError"]           true when the tool did not fail
        #   read_result(result["content"])  the result's JSON, as a dict
        #   self.record(name, ...)          notes it, for the calls after it
        if not result["isError"]:
            self.record(name, read_result(result["content"]))

        # We return the tool's result.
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

    # record(): notes in the case what a tool's result changes for later calls.
    #   def record(...)  makes a function with this name
    #   self             the Gate object it works on
    #   name: str        input: the tool that ran, "verify_customer"
    #   data: dict       input: the tool's result, read as a dict
    #   -> None          returns nothing: it writes into self.case
    def record(self, name: str, data: dict) -> None:
        # We take the email's case, a shorter name for self.case.
        case = self.case

        # If the tool was verify_customer, we note the check and its own result.
        if name == "verify_customer":
            #   Good practice: open the next step only from the check's own result (verified true), never from the model's words or from the check merely having been called.

            #   Bad practice: opening the gate once verify_customer was called: a check that failed still lets an unverified sender's request through to payment.

            # Step 3:

            # We note that the check has answered, one way or the other.
            case.checked = True

            # Only the check's own "true" names the customer and opens the next steps.
            #   data.get("verified_status")  the value in the tool's result;
            #                                None when it has none
            #   is True                      True itself, not 1 or "yes"
            #   case.customer = data         keeps who it is, such as C-16
            if data.get("verified_status") is True:
                case.customer = data

            # If the check named the customer, we set case.not_verified to an empty text: there is no reason to keep.
            if case.customer:
                case.not_verified = ""
            else:
                # Else we keep the check's reason, because why_closed() then allows only hand_to_person and says why.
                #   data.get("reason", "...")  the check's reason; else the
                #                              text behind the comma
                case.not_verified = data.get("reason", "the check gave no reason")

            # We read the check's answer: True, False, or None when the result has none.
            status = data.get('verified_status')

            # We write it as a text in small letters: str() makes "True", and .lower() makes "true".
            status_text = str(status).lower()

            # If the check named the customer, the log shows who it is: "C-16 Nora Weiss".
            if case.customer:
                who_or_why = f"{case.customer['customer_id']} {case.customer['name']}"
            else:
                # Else the log shows why the check failed, with case.not_verified.
                who_or_why = case.not_verified

            # We log the check's answer, then the customer or the reason.
            self.log(f"[3] verified_status {status_text}: " + who_or_why)

        # If the tool was a look-up, its result goes into case.looked_up, the record that combine(case, findings) takes the amounts from.
        #   LOOK_UPS.values()            "read_damage" and the other two
        #   case.looked_up[name] = data  stores it under the tool's name
        elif name in LOOK_UPS.values():
            case.looked_up[name] = data

        # If it was a payment or a hand-over, we note how the email settled, so the gate lets no second one through.
        elif name in ("pay_claim", "hand_to_person"):
            # If it was a payment, the email ended paid, with the payment's number: "paid, " and its id.
            if name == "pay_claim":
                case.settled = f"paid, {data['payment_id']}"
            else:
                # Else a person has it, with the hand-over note's number: "with a person, H-01".
                case.settled = f"with a person, {data['handover_id']}"
