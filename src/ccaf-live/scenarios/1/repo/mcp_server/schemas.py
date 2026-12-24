"""
The four tool definitions Claude sees: names, descriptions, strict schemas.

The description is the main thing Claude chooses a tool by.
  - If Claude keeps picking the wrong tool, improve these texts first.
  - A routing layer or more examples in the prompt come later, if at all.
"""

from __future__ import annotations

TEXT, NUMBER, OPTIONAL_TEXT = {"type": "string"}, {"type": "number"}, {"type": ["string", "null"]}


def tool(name: str, description: str, /, **props: dict) -> dict:
    # Step 2: Spell out each tool's expected inputs in a strict schema, so the simple checks need no code.
    #
    #   Claude writes every tool call itself, so a call could leave out a field or invent one; and when a customer is not verified yet, escalate_to_human has no customer_id, which Claude must not make up.
    #
    #   Good practice: let a tool field accept null (no value) when its value may be unknown, so Claude can say "unknown" instead of inventing a value.
    #   Bad practice: a required field with no way to say "unknown": Claude has to put something there, and may make up an id that looks real.
    #
    #   The fix is a schema where every field is required, unknown fields are refused, and a field that may be missing allows null: tool(name, description, **props) builds it.
    # "strict": True makes the Claude API hold each of Claude's calls to this input_schema.
    return {"name": name, "description": description, "strict": True,
            # Every field is in "required" and additionalProperties is False; OPTIONAL_TEXT allows null for a value that may be missing.
            "input_schema": {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}}


# Step 1: Describe the custom Model Context Protocol (MCP) tools: each says when to use it versus similar alternatives.
#
#   Claude picks a tool by reading its description, so with two look-ups described in a few words, "where is my order A-1003?" could go to either; a description that says what the tool is for, what it needs, what comes back and when another tool is right makes the choice clear.
#
#   Good practice: write each tool's description to say what it does, what it needs, what it returns and which tool to use instead, because Claude picks tools by these words.
#   Bad practice: two look-up tools described in a few words each: Claude can send an order question to the customer search, and it fails or finds nothing.
#
#   The fix is a full description for each of the four tools: what it does, what it needs, what it returns and which tool to use instead; tool(name, description, **props) turns each one into a definition.
TOOLS = [
    # get_customer says that only an email match verifies who is writing, and that several customers can share a name.
    tool("get_customer",
         "Find a customer. Pass the email whenever you have it: only an email match verifies who is writing. Pass a "
         "name only if there is no email; several customers can share one. Returns a list, empty if nobody matches. "
         "Call it before lookup_order or process_refund, for example for \"Hi, I'm asha@example.com\". For an order number "
         "use lookup_order.",
         email=OPTIONAL_TEXT, name=OPTIONAL_TEXT),
    # lookup_order says what it does not do (find customers or list their orders), so Claude doesn't mix up the two look-ups.
    tool("lookup_order",
         "Get one order by order_id, format A-1234: item, total in dollars, status, delivery date. It does not find "
         "customers or list a customer's orders: use get_customer for the person, and ask for the order number. Use it "
         "for questions like \"where is my order A-1003?\".",
         order_id=TEXT),
    # process_refund names its limits, and when escalate_to_human is the right tool instead.
    tool("process_refund",
         "Pay money back for ONE delivered order of a verified customer. amount is in dollars, more than 0 and at most "
         "what is left of the order total. Call lookup_order first. It cannot be undone. Returns the refund_id and the "
         "status. For store credit, an exchange or more than $500 use escalate_to_human.",
         customer_id=TEXT, order_id=TEXT, amount=NUMBER),
    # escalate_to_human says when to use it and when not: an angry customer with a simple problem stays with the other tools.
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
# SCHEMAS maps each tool's name to its input_schema, for input_problem(name, args) in server.py.
SCHEMAS = {t["name"]: t["input_schema"] for t in TOOLS}
