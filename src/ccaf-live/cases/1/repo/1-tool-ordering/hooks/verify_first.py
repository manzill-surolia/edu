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

    #   Good practice: Mark a user as verified only from the tool's own result, and only on one match by a unique key such as email, never from what the model says it found.

    #   Bad practice: Verifying by name and taking the first match: when two customers share a name, the refund goes to the wrong person.

    # after_tool(): the PostToolUse hook that reads get_customer's result and keeps the customer it verifies.
    #   def after_tool(...)  makes a method with this name; use_tool() in
    #                        agent/loop.py calls it after get_customer ran
    #   self                 the VerifyFirst object of this conversation
    #   event: dict          input: the tool's name, input and tool_response
    #   -> dict              returns {}: no opinion, the result goes on
    def after_tool(self, event: dict) -> dict:
        # Step 3:

        # We turn the tool's result (event["tool_response"]) into a dict with read_result(); plain text or nothing gives {}.
        found = read_result(event["tool_response"])

        # We take the list of customers it matched with get(); no "matches" key gives an empty list.
        matches = found.get("matches", [])

        # Only one match, found by email, verifies a customer; a match by name verifies nobody, even when it finds one person.
        #   found.get("matched_by")  "email" or "name": how it searched
        #   len(matches) == 1        True when one customer came back
        if found.get("matched_by") == "email" and len(matches) == 1:
            # The verified customer_id is kept in self.verified, which before_tool(event) checks on every later call.
            #   matches[0]       the first, and only, customer in the list
            #   ["customer_id"]  their id, "C-102"
            self.verified = matches[0]["customer_id"]

            # We log the customer that is now verified.
            self.log(f"[3] get_customer: one match by email, verified {self.verified}")
        else:
            # Otherwise self.verified stays as it was: we only log how many matches came back and by what, and that this call verifies nobody new.
            self.log(f"[3] get_customer: {len(matches)} match(es) by {found.get('matched_by')}, nobody verified")

        # {} means the hook has no opinion, so the result goes on to the model unchanged.
        return {}

    # before_tool(): the PreToolUse hook that stops a call until a customer is verified, and stops any call for someone else.
    #   def before_tool(...)  makes a method with this name; use_tool() in
    #                         agent/loop.py calls it before lookup_order
    #                         and process_refund run
    #   self                  the VerifyFirst object of this conversation
    #   event: dict           input: the tool's full name and its input
    #   -> dict               returns deny(reason) to stop the call, or {}
    #                         to let it run
    def before_tool(self, event: dict) -> dict:
        # We take the tool's short name: removeprefix() drops PREFIX, so "mcp__support__process_refund" becomes "process_refund".
        name = event["tool_name"].removeprefix(PREFIX)

        # We take the tool's input, a dict such as {"customer_id": "C-102", "order_id": "A-2002", "amount": 64.0}.
        args = event["tool_input"]

        #   Good practice: Enforce a must-happen-first rule in a PreToolUse hook that denies the call, because the model follows a prompt's instructions most of the time, not every time.

        #   Bad practice: Writing "always verify first" in the system prompt and stopping there: on some runs the model skips the check, and money goes to someone nobody verified.

        # Step 4:

        # If self.verified is still None, get_customer has verified nobody yet, so the call is denied.
        if self.verified is None:
            # The denied call's name is kept in self.denied, the list of calls this hook stopped.
            self.denied.append(name)

            # We log that the call was denied because nobody is verified yet.
            self.log(f"[4] {name}: DENIED, no customer is verified yet")

            # deny(reason) is the Agent SDK's answer for "don't run this tool"; the model reads the reason, which names get_customer as the call to make first, as the tool's error.
            return deny("No customer is verified in this conversation. Call get_customer with the email the "
                        "customer wrote from (ask for it if you don't have it), then make this call again.")

        #   Good practice: Check in code that every ID in a tool call belongs to the verified user, because the model writes those IDs itself and can pass someone else's.

        #   Bad practice: Checking only that someone is verified: a verified customer can then read, or be refunded for, another customer's order.

        # Step 6:

        # We take the call's order_id with get(), "A-2002"; a call with no order_id gives None.
        order_id = args.get("order_id")

        # We look up that order in store.ORDERS with get(); no order_id, or one that doesn't exist, gives None.
        order = store.ORDERS.get(order_id)

        # Another customer's order, or another customer_id in the call (a call with no customer_id counts as the verified one's), is denied with a reason the model can pass on.
        #   order and ...                 only when the order exists: is
        #                                 its owner someone else?
        #   args.get("customer_id", ...)  the call's customer_id; the
        #                                 verified one's when it has none
        #   != self.verified              True when it is someone else
        #   ... or ...                    either one is enough to deny
        if (order and order["customer_id"] != self.verified) or args.get("customer_id", self.verified) != self.verified:
            # We keep the denied call's name in self.denied.
            self.denied.append(name)

            # We log that the call is not for the verified customer's order or id.
            self.log(f"[6] {name}: DENIED, not the order or the id of {self.verified}")

            # We return deny() with a reason that names the verified customer and tells the model to say it can only help with the customer's own orders.
            return deny(f"The verified customer is {self.verified}. This call is for another customer or another "
                        "customer's order, so it will not run. Tell the customer you can only help with their own orders.")

        # Otherwise the call is for the verified customer: we log that it is allowed.
        self.log(f"[6] {name}: allowed for {self.verified}")

        # The hook returns {}, so the call runs; an order id that doesn't exist then fails in the tool.
        return {}
