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
        # Step 3: Verify the customer from get_customer's result.
        #   Why: only exactly one match by email says who is writing.
        #   - A match by name verifies nobody: two people can share a name.
        #   - The verified customer holds for the rest of this conversation.
        found = read_result(event["tool_response"])
        matches = found.get("matches", [])
        if found.get("matched_by") == "email" and len(matches) == 1:
            self.verified = matches[0]["customer_id"]
            self.log(f"[3] get_customer: one match by email, verified {self.verified}")
        else:
            self.log(f"[3] get_customer: {len(matches)} match(es) by {found.get('matched_by')}, nobody verified")
        return {}

    def before_tool(self, event: dict) -> dict:
        name, args = event["tool_name"].removeprefix(PREFIX), event["tool_input"]
        # Step 4: Deny the call while nobody is verified.
        #   Why: no order may be read or refunded for an unknown person.
        #   - The reason names the call to make first.
        #   - So Claude can take the allowed route by itself.
        if self.verified is None:
            self.denied.append(name)
            self.log(f"[4] {name}: DENIED, no customer is verified yet")
            return deny("No customer is verified in this conversation. Call get_customer with the email the "
                        "customer wrote from (ask for it if you don't have it), then make this call again.")

        # Step 6: Allow the call only for the verified customer's own data.
        #   Why: being verified must not open another customer's orders.
        #   - Their own order, and a refund paid to them; all else is denied.
        #   - Whatever customer_id the call names makes no difference.
        order = store.ORDERS.get(args.get("order_id"))
        if (order and order["customer_id"] != self.verified) or args.get("customer_id", self.verified) != self.verified:
            self.denied.append(name)
            self.log(f"[6] {name}: DENIED, not the order or the id of {self.verified}")
            return deny(f"The verified customer is {self.verified}. This call is for another customer or another "
                        "customer's order, so it will not run. Tell the customer you can only help with their own orders.")
        self.log(f"[6] {name}: allowed for {self.verified}")
        return {}
