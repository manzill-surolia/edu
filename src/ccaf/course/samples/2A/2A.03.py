"""2A.03 · Designing Tool Input Schemas for Precision and Reliability

Problem: A loose lookup(q) tool takes one free-text string. Claude has to guess
what format to put in it, and the backend has to parse whatever arrives: the
order id, the customer's email and what they want to know all end up in one
ambiguous string.

Solution: The input schema is the biggest lever on call reliability. A precise
find_order tool has descriptive names, one fact per field, a description per
field, an enum, a format and a pattern (rules strict mode can't enforce go in the
descriptions). The same request goes to each tool (strict on), the inputs Claude
produced are printed, and the backend uses the precise input as is.

Flow:
  Two schemas: loose lookup(q) -> precise find_order fields
  Each tool:   send the same request -> print Claude's input ↺
  Backend:     read the fields directly -> check id and email -> report the status

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json prints the inputs Claude produced.
import json

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# A one-order stand-in database. The backend answers only if id and email match.
ORDERS = {"A-1002": {"email": "jo@example.com", "sku": "SKU-7", "status": "shipped"}}

# Step 1 (LOOSE): one ambiguous string. Claude has to guess the format, and so
# does the code.
LOOSE = {
    "name": "lookup",  # says nothing about what it looks up
    "description": "Look something up in the shop.",
    "strict": True,  # strict is on, but there is almost nothing to enforce
    "input_schema": {
        "type": "object",
        "properties": {"q": {"type": "string"}},  # a bare string named q
        "required": ["q"],
        "additionalProperties": False,  # no other keys
    },
}

# Step 2 (PRECISE): names that say what goes in, one fact per field, constraints where
# strict mode supports them (enum, format, a simple pattern). Strict mode does not
# support minLength/maxLength/minimum/maximum, so those rules go in descriptions.
PRECISE = {
    "name": "find_order",  # a name that says what it does
    "description": "Find one order and check that it belongs to the customer. "
    "Use it when a customer asks about an order they placed.",  # what + when
    "strict": True,  # the input is generated to match the schema below
    "input_schema": {
        "type": "object",
        "properties": {
            # The order id, constrained by a pattern.
            "order_id": {
                "type": "string",
                "pattern": "^A-[0-9]{4}$",  # A- and four digits
                "description": "Order id as printed on the receipt, e.g. A-1002.",
            },
            # The email, constrained by a format.
            "customer_email": {
                "type": "string",
                "format": "email",  # must be an email address
                "description": "Email address the order was placed with.",
            },
            # What the customer wants, as a closed set instead of free text.
            "topic": {
                "type": "string",
                "enum": ["status", "delivery", "items", "payment"],  # one of these
                "description": "What the customer wants to know about the order.",
            },
        },
        "required": ["order_id", "customer_email", "topic"],  # all three, always
        "additionalProperties": False,  # nothing else
    },
}

# One request that carries all three facts (id, email, topic) in plain prose.
REQUEST = ("Hi, this is jo@example.com. The kettle from my order A-1002 still "
           "hasn't turned up. Can you check where it is? Use your tool.")


# Sends the request with only one tool on offer and returns the input Claude wrote
# for it, so the two schemas can be compared side by side.
def inputs_for(tool: dict) -> dict | None:
    """Send the request with one tool and return the input Claude gave it."""
    # Step 3: the same request each time; only the tool differs.
    response = client.messages.create(
        model=MODEL,
        max_tokens=16000,
        tools=[tool],  # one tool at a time
        messages=[{"role": "user", "content": REQUEST}],
    )
    # A cut-off or refused turn has no usable tool input.
    if response.stop_reason in ("max_tokens", "refusal"):
        raise RuntimeError(f"stopped early: {response.stop_reason}")
    # The first tool_use block's input, or None if Claude didn't call the tool.
    return next((b.input for b in response.content if b.type == "tool_use"), None)


# The tool's server side, for the precise schema.
def backend(args: dict) -> str:
    """With the precise schema the backend reads fields; no parsing, no guessing."""
    # Step 5: read the fields directly; each one holds a single fact.
    order = ORDERS.get(args.get("order_id", ""))
    # Step 6: the order must exist and belong to the email that asked.
    if order is None or order["email"] != args.get("customer_email"):
        return "no matching order for that id and email"
    # Step 7: report the status, and what the customer asked about.
    return f"{args['order_id']} is {order['status']} (asked about {args['topic']})"


# Compare the inputs each schema produced, then hand the precise one to the backend.
if __name__ == "__main__":
    produced = {}  # tool name -> the input Claude gave it
    for tool in (LOOSE, PRECISE):
        # Steps 3-4: get Claude's input for this tool and print it.
        produced[tool["name"]] = args = inputs_for(tool)
        print(f"{tool['name']:11} input: {json.dumps(args) if args else '(no call)'}")
    # The loose q string still needs parsing; the precise fields go straight in.
    print("\nThe loose input still has to be parsed. The precise one is used as is:")
    if produced["find_order"]:
        print("  find_order ->", backend(produced["find_order"]))  # Steps 5-7
