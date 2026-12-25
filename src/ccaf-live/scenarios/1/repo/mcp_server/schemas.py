"""
The four tool definitions Claude sees: names, descriptions, strict schemas.

The description is the main thing Claude chooses a tool by.
  - If Claude keeps picking the wrong tool, improve these texts first.
  - A routing layer or more examples in the prompt come later, if at all.
"""

from __future__ import annotations

TEXT, NUMBER, OPTIONAL_TEXT = {"type": "string"}, {"type": "number"}, {"type": ["string", "null"]}


#   Good practice: let a tool field accept null (no value) when its value may be unknown, so the model can say "unknown" instead of inventing a value.

#   Bad practice: a required field with no way to say "unknown": the model has to put something there, and may make up an id that looks real.

# tool(): builds one strict tool definition from a name, a description and the tool's fields.
#   def tool(...)     makes a function with this name; TOOLS below calls it
#                     once for each of the four tools
#   name: str         input: the tool's name, "lookup_order"
#   description: str  input: what it does and when to use another tool
#   /                 the inputs before it go by position, not name
#   **props: dict     input: the fields, given by name, collected in a dict:
#                     order_id=TEXT gives {"order_id": {"type": "string"}}
#   -> dict           returns the definition that the API reads
def tool(name: str, description: str, /, **props: dict) -> dict:
    # Step 2:

    # We return the definition: every field is required, so a value that may be unknown has a type that allows null (OPTIONAL_TEXT).
    #   "strict": True                 the input must match the schema
    #   "properties": props            the fields and the type of each
    #   "required": list(props)        every field name: ["order_id"]
    #   "additionalProperties": False  no field outside the list is allowed
    return {"name": name, "description": description, "strict": True,
            "input_schema": {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}}


#   Good practice: write each tool's description to say what it does, what it needs, what it returns and which tool to use instead, because the model picks tools by these words.

#   Bad practice: two look-up tools described in a few words each: the model can send an order question to the customer search, and it fails or finds nothing.

# Step 1:

# TOOLS holds four tool() definitions, each saying when another tool is right: only an email verifies, lookup_order finds no customers, process_refund names its limits, anger is no reason to escalate.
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

# SCHEMAS maps each tool's name to its input_schema, for input_problem(name, args) in server.py (the braces are a short for loop that builds a dict).
#   {... for t in TOOLS}          goes through the definitions: t is each
#   t["name"]: t["input_schema"]  the key "lookup_order" leads to its schema
SCHEMAS = {t["name"]: t["input_schema"] for t in TOOLS}
