"""
The hook: no order look-up and no refund until a customer is verified.

Only get_customer's result can verify who is writing.
  - before_tool() is a PreToolUse hook, after_tool() a PostToolUse hook.
  - Both use the Agent SDK's shapes: an event dict in, a dict out.
  - {} means "no opinion, go ahead".
"""

from __future__ import annotations

from agent.options import PREFIX, quiet
from backend import store
from mcp_server.tools import read_result


def deny(reason: str) -> dict:
    """The Agent SDK's answer format for "don't run this tool". Claude receives the reason as the tool's error."""
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


class VerifyFirst:
    """The rule for one conversation. `verified` is filled from a tool's result, never from what Claude says."""

    def __init__(self, log=quiet):
        self.verified: str | None = None  # the customer_id get_customer matched by email
        self.denied: list[str] = []  # the calls this hook stopped
        self.log = log

    def after_tool(self, event: dict) -> dict:
        # Step 3: Track successful verification: keep the verified customer ID only when get_customer matched one email.
        #
        #   Two customers of this shop are called John Smith (C-101 and C-102). When Claude looks up the name from the message, get_customer finds both, and picking the first one sent the $64 refund for order A-2002 to the wrong John. Only the email the customer wrote from points to exactly one person.
        #
        #   Good practice: Mark a user as verified only from the tool's own result, and only on one match by a unique key such as email, never from what Claude says it found.
        #   Bad practice: Verifying by name and taking the first match: when two customers share a name, the refund goes to the wrong person.
        #
        #   So after get_customer runs, the PostToolUse hook reads the tool's own result, never what Claude says, and keeps a customer_id only for a single match by email: VerifyFirst.after_tool(event).
        # read_result(content) takes the JSON out of the tool's result, which the event carries as tool_response.
        found = read_result(event["tool_response"])
        matches = found.get("matches", [])
        # Only one match, found by email, verifies a customer; a match by name verifies nobody, even when it finds one person.
        if found.get("matched_by") == "email" and len(matches) == 1:
            # The verified customer_id is kept in self.verified, which before_tool(event) checks on every later call.
            self.verified = matches[0]["customer_id"]
            self.log(f"[3] get_customer: one match by email, verified {self.verified}")
        else:
            # Otherwise self.verified stays as it was: this call verifies nobody new.
            self.log(f"[3] get_customer: {len(matches)} match(es) by {found.get('matched_by')}, nobody verified")
        # {} means the hook has no opinion, so the result goes on to Claude unchanged.
        return {}

    def before_tool(self, event: dict) -> dict:
        name, args = event["tool_name"].removeprefix(PREFIX), event["tool_input"]
        # Step 4: Block downstream tool calls until prerequisite steps have completed: deny while nobody is verified.
        #
        #   lookup_order and process_refund come downstream of get_customer: they are only safe once we know who is writing. In the run without the hook, Claude paid the refund for order A-2002 to C-101 without verifying anyone. A rule in the prompt makes the right order likely, but it can't make the wrong order impossible.
        #
        #   Good practice: Enforce a must-happen-first rule in a PreToolUse hook that denies the call, because Claude follows a prompt's instructions most of the time, not every time.
        #   Bad practice: Writing "always verify first" in the system prompt and stopping there: on some runs Claude skips the check, and money goes to someone nobody verified.
        #
        #   So before either tool runs, the PreToolUse hook checks self.verified and, while it is None, denies the call with a reason that names the call to make first: VerifyFirst.before_tool(event).
        # No get_customer result has verified anyone yet, so this call must not run.
        if self.verified is None:
            # The denied call's name is kept in self.denied, the list of calls this hook stopped.
            self.denied.append(name)
            self.log(f"[4] {name}: DENIED, no customer is verified yet")
            # deny(reason) is the Agent SDK's answer for "don't run this tool"; Claude reads the reason as the tool's error.
            return deny("No customer is verified in this conversation. Call get_customer with the email the "
                        "customer wrote from (ask for it if you don't have it), then make this call again.")

        # Step 6: Issue refund only if customer verified via get_customer, and only for that customer's own orders.
        #
        #   Being verified must not open other people's data. Once the John who wrote from jsmith.home@example.com is verified as C-102, he may read his own order A-2002 and be refunded for it, but a call for C-101's order A-2001, or a refund paid to customer_id C-101, would still reach the wrong person.
        #
        #   Good practice: Check in code that every ID in a tool call belongs to the verified user, because Claude writes those IDs itself and can pass someone else's.
        #   Bad practice: Checking only that someone is verified: a verified customer can then read, or be refunded for, another customer's order.
        #
        #   So the hook looks up the order the call names and denies the call when that order, or the customer_id in it, belongs to anyone but the verified customer: VerifyFirst.before_tool(event).
        # store.ORDERS gives the order the call names, with the customer_id of its owner.
        order = store.ORDERS.get(args.get("order_id"))
        # Another customer's order, or another customer_id in the call, is denied with a reason Claude can pass on.
        if (order and order["customer_id"] != self.verified) or args.get("customer_id", self.verified) != self.verified:
            self.denied.append(name)
            self.log(f"[6] {name}: DENIED, not the order or the id of {self.verified}")
            return deny(f"The verified customer is {self.verified}. This call is for another customer or another "
                        "customer's order, so it will not run. Tell the customer you can only help with their own orders.")
        # Otherwise the call is for the verified customer, so the hook returns {} and it runs; an order id that doesn't exist then fails in the tool.
        self.log(f"[6] {name}: allowed for {self.verified}")
        return {}
