"""
S1.2 · The four tool definitions Claude sees: names, descriptions and strict schemas

The description is the main thing Claude chooses a tool by. If Claude keeps picking the wrong tool, improve these
texts first; a routing layer or more examples in the prompt come later, if at all.
"""

from __future__ import annotations

TEXT, NUMBER, OPTIONAL_TEXT = {"type": "string"}, {"type": "number"}, {"type": ["string", "null"]}


def tool(name: str, description: str, /, **props: dict) -> dict:
    # Step 2: The schema does the simple checks. Every field is listed in "required" and unknown fields are
    # refused; a field that may be missing allows null. strict makes the Claude API hold Claude to this.
    return {"name": name, "description": description, "strict": True,
            "input_schema": {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}}


# Step 1: The description is what Claude chooses by. Each one says what the tool is for, the input format,
# what comes back, and when another tool is right. The two look-ups are the easiest to mix up, so they also
# show a message they are meant for.
TOOLS = [
    tool("get_customer",
         "Find a customer. Pass the email whenever you have it: only an email match verifies who is writing. Pass a "
         "name only if there is no email; several customers can share one. Returns a list, empty if nobody matches. "
         "Call it before lookup_order or process_refund, for example for \"Hi, I'm asha@example.com\". For an order number "
         "use lookup_order.",
         email=OPTIONAL_TEXT, name=OPTIONAL_TEXT),
    tool("lookup_order",
         "Get one order by order_id, format A-1234: item, total in dollars, status, delivery date. It does not find "
         "customers or list a customer's orders: use get_customer for the person, and ask for the order number. Use it "
         "for questions like \"where is my order A-1003?\".",
         order_id=TEXT),
    tool("process_refund",
         "Pay money back for ONE delivered order of a verified customer. amount is in dollars, more than 0 and at most "
         "what is left of the order total. Call lookup_order first. It cannot be undone. Returns the refund_id and the "
         "status. For store credit, an exchange or more than $500 use escalate_to_human.",
         customer_id=TEXT, order_id=TEXT, amount=NUMBER),
    tool("escalate_to_human",
         "Hand the case to a person who can't see this chat. Use it when the customer asks for a person, policy doesn't "
         "cover the request or requires a person, or you are stuck. Don't use it for an angry customer with a simple "
         "problem: solve that with the other tools. customer_id is null if the customer isn't verified. Returns a "
         "ticket_id to give to the customer.",
         customer_id=OPTIONAL_TEXT,
         reason={"type": "string", "enum": ["customer_asked", "policy_gap", "over_limit", "no_progress"]},
         root_cause={"type": "string", "description": "What is wrong and what the customer wants, in one or two sentences"},
         refund_amount={"type": ["number", "null"], "description": "Dollars the customer wants back. null if it isn't about a "
                                                                   "refund or the amount isn't known"},
         recommended_action={"type": "string", "description": "What the person should do next"}),
]
SCHEMAS = {t["name"]: t["input_schema"] for t in TOOLS}
