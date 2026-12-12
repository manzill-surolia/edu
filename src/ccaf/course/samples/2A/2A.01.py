"""2A.01 · How Claude Selects Tools — The Role of Descriptions

Problem: A shop's support assistant has three tools with vague names and
descriptions (get_data "Gets data.", lookup, fetch_info). Claude picks a tool by
matching the request against each tool's name and description, so when nothing
says which tool reads orders, stock or policies, it has nothing to match and
reaches for the wrong tool or none.

Solution: Give each tool a precise description that says what it does, what it
takes and returns, and when to call it. The same three questions are routed
against the vague palette and the precise one, and a table shows Claude's picks
and how many each palette got right.

Flow:
  Palettes:      vague tools -> precise tools -> right tool per question
  Each question: Claude picks (vague) -> Claude picks (precise) -> mark wrong picks ↺
  Report:        one row per question -> correct out of 3 each

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()


# Builds one tool definition with a single string input. A precise tool also
# passes param_doc, so the input itself says what goes in.
def tool(name: str, description: str, param: str, param_doc: str = "") -> dict:
    # The input field: a string, plus its description when one is given.
    prop = {"type": "string", **({"description": param_doc} if param_doc else {})}
    return {
        "name": name,                # what Claude calls the tool
        "description": description,  # what Claude matches the request against
        "strict": True,  # Claude's input must match the schema exactly
        # The input: one required string parameter and nothing else.
        "input_schema": {
            "type": "object",
            "properties": {param: prop},  # the one input field
            "required": [param],
            "additionalProperties": False,  # reject any extra keys
        },
    }


# Step 1 (VAGUE): behind the scenes get_data reads orders, lookup reads stock and
# fetch_info reads policies, but nothing here says so. Claude has nothing to match.
VAGUE = [
    tool("get_data", "Gets data.", "id"),        # really: orders
    tool("lookup", "Looks things up.", "q"),     # really: stock
    tool("fetch_info", "Fetches info.", "key"),  # really: return policies
]

# Step 2 (PRECISE): what it does, inputs and outputs, and when to call it. Each
# input is documented too, with an example value.
PRECISE = [
    tool("get_order",  # orders
         "Look up one order by its id. Returns the items, the order status "
         "(placed, shipped, delivered, backordered) and the delivery date. Call it "
         "whenever the customer asks about a specific order.",  # when to call it
         "order_id", "Order id, e.g. A-1001"),
    tool("check_stock",  # stock
         "Check stock for one product SKU. Returns units on hand and the next "
         "restock date. Call it when the customer asks whether a product is "
         "available or when it will be back.",  # when to call it
         "sku", "Product SKU, e.g. SKU-7"),
    tool("get_return_policy",  # return policies
         "Return the shop's return and refund rules for a product category: the "
         "return window in days and who pays shipping. Call it when the customer "
         "asks whether they can return or exchange something.",  # when to call it
         "category", "Product category, e.g. kitchen"),
]

# Step 3: each question, with the tool a correct router would pick in each palette
# (the vague ones by the backend job they secretly do).
QUESTIONS = [
    ("Where is my order A-1002?", "get_data", "get_order"),    # an order
    ("Is SKU-7 back in stock yet?", "lookup", "check_stock"),  # stock
    ("Can I still return a kettle I bought 40 days ago?", "fetch_info",  # a policy
     "get_return_policy"),
]


# Asks Claude for its first pick from one palette. Only the choice is tested,
# so the tools are never actually run.
def pick(question: str, palette: list[dict]) -> str:
    """One routing call: which tool, if any, does Claude reach for first?"""
    # Steps 4-5: Claude matches the question against the palette's names and descriptions.
    response = client.messages.create(
        model=MODEL,
        max_tokens=16000,
        output_config={"effort": "low"},  # routing is a cheap decision
        system="You are the support assistant for a small online shop.",
        tools=palette,  # the only thing that differs between the two runs
        messages=[{"role": "user", "content": question}],
    )
    # A cut-off or refused turn has no reliable pick, so report the stop reason.
    if response.stop_reason in ("max_tokens", "refusal"):
        return f"[{response.stop_reason}]"
    # The first tool_use block is the pick; no tool_use means Claude answered without one.
    calls = [b.name for b in response.content if b.type == "tool_use"]
    return calls[0] if calls else "(no tool)"


# Route every question against both palettes and print a table of the picks.
if __name__ == "__main__":
    print(f"{'question':52} {'vague palette':16} {'precise palette'}")  # table header
    score = {"vague": 0, "precise": 0}  # right picks per palette
    for question, vague_right, precise_right in QUESTIONS:
        # Steps 4-5: the same question goes to the vague palette, then the precise one.
        vague, precise = pick(question, VAGUE), pick(question, PRECISE)
        # Step 6: score each pick against the expected tool...
        score["vague"] += vague == vague_right
        score["precise"] += precise == precise_right
        # ...and mark a wrong pick (or no tool) with an x in the table.
        v = f"{vague}{'' if vague == vague_right else ' x'}"
        p = f"{precise}{'' if precise == precise_right else ' x'}"
        print(f"{question:52} {v:16} {p}")  # Step 7: one row per question
    # Step 8: how many of the 3 questions each palette routed correctly.
    print(f"\ncorrect: vague {score['vague']}/3, precise {score['precise']}/3"
          "  (x = wrong tool or none)")
