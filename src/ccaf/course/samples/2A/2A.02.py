"""2A.02 · Writing Tool Descriptions That Route Correctly

Problem: Two near tools such as get_order and track_shipment both deal with an
order's progress, and a description that only says what a tool does gives Claude
no boundary: "has it shipped?" and "where is it?" drift to the wrong tool, and
requests that need no tool can still trigger one. Without tests, nobody sees
which requests misroute.

Solution: Write every description in three parts: what the tool does, when to
use it, and what it does not handle, naming the tool to use instead. A small
routing suite checks them with positive cases, negative cases (no tool, or a
different one) and disambiguation between the two near tools, and prints PASS or
FAIL per case with a summary per kind.

Flow:
  Describe:  what it does -> when to use it -> what it doesn't do
  Each case: Claude routes the request -> compare with expected -> PASS or FAIL ↺
  Summary:   passes per kind -> total passed

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: Counter tallies passes and totals per kind of test case.
from collections import Counter

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()


# Joins the three parts in a fixed order, so every tool states its job, its
# trigger and its boundary the same way.
def describe(does: str, use_when: str, not_for: str) -> str:
    """THREE-PART DESCRIPTION: what it does, when to use it, what it doesn't do."""
    # Steps 1-3: what it does, then "Use it when ...", then "It does not ...".
    return f"{does} Use it when {use_when} It does not {not_for}"


# Builds one strict tool definition with a single string input and an example value.
def tool(name: str, description: str, param: str, example: str) -> dict:
    return {
        "name": name,                # what Claude calls the tool
        "description": description,  # the three-part text Claude routes on
        "strict": True,  # Claude's input must match the schema exactly
        "input_schema": {  # one required string, with an example in its description
            "type": "object",
            "properties": {param: {"type": "string", "description": f"e.g. {example}"}},
            "required": [param],  # Claude must always send it
            "additionalProperties": False,  # reject any extra keys
        },
    }


# Three tools. get_order and track_shipment are near neighbours, so each one's
# "does not" part names the other; check_stock rules out jobs it can't do.
TOOLS = [
    tool("get_order", describe(
        "Returns an order's items, payment status and order status (placed, "  # does
        "shipped, delivered, backordered).",
        "the customer asks what they ordered or whether an order has shipped.",  # use when
        "give carrier tracking or arrival dates: use track_shipment for those."),  # does not
        "order_id", "A-1001"),
    tool("track_shipment", describe(
        "Returns the carrier, tracking number, latest scan and estimated arrival "  # does
        "for an order that has already shipped.",
        "the customer asks where a parcel is or when it will arrive.",  # use when
        "say what is in the order or whether it has shipped: use get_order."),  # does not
        "order_id", "A-1001"),
    tool("check_stock", describe(
        "Returns units on hand and the next restock date for one product SKU.",  # does
        "the customer asks if a product is available or when it is restocked.",  # use when
        "reserve stock or look up orders."),  # does not
        "sku", "SKU-7"),
]

# The routing suite: (kind, request, expected tool or None for "answer without a tool")
CASES = [
    # POSITIVE: the request clearly belongs to one tool.
    ("positive", "What did I order in A-1001?", "get_order"),
    ("positive", "Do you have SKU-7 in stock?", "check_stock"),
    # NEGATIVE: no tool at all, or not the tool the wording might suggest.
    ("negative", "What are your opening hours?", None),
    ("negative", "Write a short poem about kettles.", None),
    ("negative", "When will SKU-7 be restocked?", "check_stock"),  # not get_order
    # DISAMBIGUATION: the two near tools, told apart by their "does not" parts.
    ("disambiguation", "Has order A-1002 shipped yet?", "get_order"),
    ("disambiguation", "Where is my A-1002 parcel right now?", "track_shipment"),
]


# One routing call: the tool Claude picks for the request, or None if it answers
# directly. The tools are never run; only the choice is tested.
def route(request: str) -> str | None:
    # Step 4: Claude reads the three-part descriptions and picks a tool, or none.
    response = client.messages.create(
        model=MODEL,
        max_tokens=16000,
        output_config={"effort": "low"},  # routing is a cheap decision
        system="You are the support assistant for a small online shop.",
        tools=TOOLS,  # all three tools on every request
        messages=[{"role": "user", "content": request}],
    )
    # A cut-off or refused turn has no reliable pick, so report the stop reason.
    if response.stop_reason in ("max_tokens", "refusal"):
        return f"[{response.stop_reason}]"
    # The first tool_use block is the pick; no tool_use means "answered without a tool".
    calls = [b.name for b in response.content if b.type == "tool_use"]
    return calls[0] if calls else None


# Runs every case, prints PASS or FAIL for each, then a summary per kind.
def run_suite() -> None:
    passed, total = Counter(), Counter()  # per kind: cases passed, cases run
    for kind, request, expected in CASES:
        got = route(request)  # Step 4: route the request
        ok = got == expected  # Step 5: compare with the expected tool (or None)
        passed[kind] += ok
        total[kind] += 1
        # Step 6: PASS or FAIL, with what was expected and what Claude picked.
        print(f"{'PASS' if ok else 'FAIL'}  {kind:15} {request:40} "
              f"expected {expected or 'no tool'}, got {got or 'no tool'}")
    print()
    # Step 7: passes per kind (positive, negative, disambiguation).
    for kind in total:
        print(f"{kind:15} {passed[kind]}/{total[kind]}")
    print(f"{'all':15} {sum(passed.values())}/{len(CASES)}")  # Step 8: total passed


# Show one full three-part description, then run the suite.
if __name__ == "__main__":
    print("get_order:", TOOLS[0]["description"], "\n")
    run_suite()
