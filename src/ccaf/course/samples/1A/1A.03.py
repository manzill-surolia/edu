"""1A.03 · Perception, Reasoning, Action, and Observation

Problem: "When will order A-1001 arrive?" takes several tool calls, and each one
depends on what the last returned: the order gives the SKU, and the SKU gives the
restock date. A single model call can't follow that chain.

Solution: The agentic loop written out by hand. Each pass is one cycle: perceive
(Claude gets the goal plus every observation so far), reason (it decides what to
do), act (we run the tool calls it asked for) and observe (the results go back
in). The loop ends when Claude answers without asking for a tool.

Flow:
  Each pass: perceive (goal + results) -> reason (pick next move) -> act (run tool calls) -> observe (results back) ↺
  Done:      no tool_use in the reply -> return Claude's answer

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json formats tool results as text.
import json

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# A tiny shop backend. The agent can only reach it through the tools below.
ORDERS = {"A-1001": {"sku": "SKU-7", "qty": 2, "status": "backordered"}}  # id -> order
STOCK = {"SKU-7": {"on_hand": 0, "restock_date": "2026-10-14"}}  # SKU -> stock level

# The two tools. Their descriptions are what Claude reasons over in step 2, so
# each one says what it returns and when to use it.
TOOLS = [
    # get_order: order id in; SKU, quantity and status out.
    {
        "name": "get_order",  # the name Claude uses to call it
        "description": "Look up an order by id, e.g. A-1001. Returns the SKU, "
        "quantity and status. Use it before answering any question about an order.",
        "strict": True,  # Claude's input must match the schema exactly
        "input_schema": {  # one required string: the order id
            "type": "object",
            "properties": {"order_id": {"type": "string"}},  # one string field
            "required": ["order_id"],
            "additionalProperties": False,  # no other keys allowed
        },
    },
    # check_stock: SKU in; units on hand and the next restock date out.
    {
        "name": "check_stock",  # the name Claude uses to call it
        "description": "Check stock for a SKU, e.g. SKU-7. Returns units on hand "
        "and the next restock date.",
        "strict": True,  # Claude's input must match the schema exactly
        "input_schema": {  # one required string: the SKU
            "type": "object",
            "properties": {"sku": {"type": "string"}},  # one string field
            "required": ["sku"],
            "additionalProperties": False,  # no other keys allowed
        },
    },
]


# Step 3's worker: runs one tool call in code and returns its result as text.
def run_tool(name: str, args: dict) -> str:
    """Execute one tool call. Raises KeyError when there is nothing to return."""
    # Order lookup. A missing id raises KeyError, which agent() turns into is_error.
    if name == "get_order":
        return json.dumps(ORDERS[args["order_id"]])
    # Stock lookup by SKU (Claude gets the SKU from an earlier get_order result).
    if name == "check_stock":
        return json.dumps(STOCK[args["sku"]])
    # A tool name we don't know is handled like a failed lookup.
    raise KeyError(f"unknown tool {name}")


# The agentic loop: perceive, reason, act, observe, and repeat until Claude answers.
def agent(goal: str) -> str:
    # The history is what Claude perceives on each pass: the goal, then every turn
    # and every result so far.
    messages = [{"role": "user", "content": goal}]
    while True:  # 1A.04 adds the stop conditions this loop is missing
        # Steps 1-2 (PERCEIVE + REASON): Claude sees everything so far and picks
        # the next move.
        response = client.messages.create(
            model=MODEL, max_tokens=16000, tools=TOOLS, messages=messages
        )
        # Keep Claude's turn, so the next pass sees what it already asked for.
        messages.append({"role": "assistant", "content": response.content})

        # A cut-off or refused reply can't be trusted to continue the loop.
        if response.stop_reason in ("max_tokens", "refusal"):
            raise RuntimeError(f"stopped early: {response.stop_reason}")
        # Steps 5-6 (DONE): no tool_use in the reply, so return Claude's answer.
        if response.stop_reason != "tool_use":
            return "".join(b.text for b in response.content if b.type == "text")

        # Step 3 (ACT): run every tool call from this turn.
        results = []
        for block in response.content:
            # Skip text blocks: only tool_use blocks are calls to run.
            if block.type != "tool_use":
                continue
            # A failed lookup becomes an is_error result, not a crash, so Claude can adapt.
            try:
                output, failed = run_tool(block.name, block.input), False  # it worked
            except KeyError as e:
                output, failed = f"Not found: {e}", True  # it failed: tell Claude why
            # Trace each act/observe pair so you can watch the loop work.
            print(f"  act      {block.name}({block.input})")
            print(f"  observe  {output}")
            # Package the output for Claude; tool_use_id ties it to its call.
            results.append({
                "type": "tool_result",
                "tool_use_id": block.id,  # which call this answers
                "content": output,
                "is_error": failed,  # True tells Claude the call failed
            })

        # Step 4 (OBSERVE): all results go back in one user message, then ↺ step 1.
        messages.append({"role": "user", "content": results})


# This goal needs two tools in sequence: the order gives the SKU, the SKU gives the date.
if __name__ == "__main__":
    print(agent("When will order A-1001 arrive?"))
