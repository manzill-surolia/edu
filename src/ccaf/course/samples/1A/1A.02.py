"""1A.02 · Tool Use as the Foundation of Agency

Problem: On its own a model can only write text. It can't look up an order or
act on the world, so a question about a real order gets a guess.

Solution: Tool use is how a model acts on the world. You describe a tool. Claude
answers with a tool_use block (the call). Your code runs it and sends back a
tool_result (the observation). This file does one round trip by hand, and shows
a failed call returned with is_error so that Claude can recover.

Flow:
  Round trip:  describe the tool -> Claude sends tool_use -> code runs it -> tool_result goes back -> Claude answers
  Failed call: unknown order id -> tool_result with is_error -> Claude explains, no guess

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json formats tool results as text; re validates order ids.
import json
import re

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# Stand-in for the shop's order system: the only data the tool can see.
ORDERS = {"A-1001": {"status": "shipped", "carrier": "DHL", "eta": "2026-10-06"}}

# Step 1: describe the tool. The description is all Claude has to go on when it
# decides whether and how to call it. Say what it does, when to use it, what it
# returns, what it won't do.
GET_ORDER_STATUS = {
    "name": "get_order_status",  # the name Claude puts in its tool_use block
    # What it does, when to use it, its input, what it returns, and its limits.
    "description": (
        "Look up the shipping status of one order. Use this whenever the customer "  # what + when
        "asks where an order is or when it will arrive. Input is an order id like "
        "A-1001. Returns status, carrier and ETA. Read-only: it cannot change "  # in, out
        "or cancel orders."  # and what it won't do
    ),
    "strict": True,  # Claude's input must match the schema exactly
    # The input: exactly one string, the order id. No other keys are allowed.
    "input_schema": {
        "type": "object",
        "properties": {  # the fields Claude may send
            "order_id": {"type": "string", "description": "Order id, e.g. A-1001"}
        },
        "required": ["order_id"],      # order_id must always be sent
        "additionalProperties": False,  # and no other keys
    },
}

# What a valid order id looks like, so bad input is caught before the lookup.
ORDER_ID = re.compile(r"^A-\d{4}$")


# The tool itself: ordinary code that runs on your side, never inside the model.
def get_order_status(order_id: str) -> tuple[str, bool]:
    """Returns (content, is_error). Check inputs before acting on them."""
    # Steps 6-7: a bad or unknown id is not an exception. It goes back to Claude
    # as a tool_result with is_error=True, so Claude can explain or ask again.
    # Wrong format (e.g. "1001"): say what a valid id looks like.
    if not ORDER_ID.match(order_id):
        return f"'{order_id}' is not a valid order id (expected A-1234).", True
    # Right format but no such order: say so, so Claude doesn't invent one.
    if order_id not in ORDERS:
        return f"No order {order_id}. Ask the customer to check the id.", True
    # Found it: return the order as JSON text.
    return json.dumps(ORDERS[order_id]), False


# A response holds a list of content blocks (text, tool_use, ...); keep only the text.
def text(response: anthropic.types.Message) -> str:
    return "".join(b.text for b in response.content if b.type == "text")


# One full round trip by hand: the call, the execution, the observation, the answer.
def ask(question: str) -> str:
    # The conversation starts with just the customer's question.
    messages = [{"role": "user", "content": question}]

    # Step 2 (THE CALL): Claude decides it needs the tool and says how to call it.
    first = client.messages.create(
        model=MODEL, max_tokens=16000, tools=[GET_ORDER_STATUS], messages=messages
    )
    # If Claude can answer without the tool, there's nothing to run.
    if first.stop_reason != "tool_use":
        return text(first)  # Claude answered without the tool

    # Step 3 (EXECUTION) happens in your code, never in the model.
    results = []
    for call in (b for b in first.content if b.type == "tool_use"):
        # call.input holds the arguments Claude chose; strict mode guarantees the shape.
        content, is_error = get_order_status(**call.input)
        # Print the call and its result so you can follow the round trip.
        print(f"  tool_use    {call.name}({call.input})  id={call.id}")
        print(f"  tool_result is_error={is_error}  {content}")
        # Wrap the output as a tool_result block for the next message.
        results.append({
            "type": "tool_result",
            "tool_use_id": call.id,  # ties this observation to its call
            "content": content,
            "is_error": is_error,  # True tells Claude the call failed
        })

    # Step 4 (THE OBSERVATION) goes back, and in step 5 Claude writes the answer.
    # Claude's turn (with its tool_use) and the tool_result both go back, in order.
    messages += [
        {"role": "assistant", "content": first.content},  # Claude's turn, with its tool_use
        {"role": "user", "content": results},             # our tool_result for it
    ]
    # Second call: Claude reads the result and writes the reply for the customer.
    final = client.messages.create(
        model=MODEL, max_tokens=16000, tools=[GET_ORDER_STATUS], messages=messages
    )
    return text(final)  # the answer the customer sees


# Try a real order, then one that doesn't exist.
if __name__ == "__main__":
    print(ask("Where is order A-1001?"), "\n")  # Steps 1-5: the normal round trip
    print(ask("Where is order A-9999?"))  # Steps 6-8: is_error, Claude explains, no guess
