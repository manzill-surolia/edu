"""2A.05 · Strict Tool Use and Valid Inputs

Problem: Without strict mode the schema is only a hint. Claude's input to the
reserve_stock tool can have the wrong type, a missing field or an extra key, so
the agent loop has to validate every call and send an is_error tool_result back
for a retry before any stock is reserved.

Solution: The same reserve_stock tool is used twice. With strict: True the
input is generated to match the schema (constrained decoding), so the
validate-and-retry loop is gone. Business errors such as running out of stock
still come back as is_error results either way.

Flow:
  Not strict: Claude calls reserve_stock -> code validates input -> invalid? is_error, retry ↺
  Strict:     input matches the schema -> no validation step
  Either way: reserve, or out of stock -> tool_result back -> Claude confirms

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json formats results; re checks the id patterns by hand.
import json
import re

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# Stand-in stock levels (SKU -> units on hand) and the task Claude is given.
STOCK = {"SKU-7": 5, "SKU-9": 0}
GOAL = "Reserve two units of SKU-7 for order A-1001, then confirm."
# The reserve_stock input schema, shared by the strict and the non-strict tool.
SCHEMA = {
    "type": "object",
    "properties": {
        "sku": {"type": "string", "pattern": "^SKU-[0-9]+$"},  # e.g. SKU-7
        "quantity": {"type": "integer", "enum": [1, 2, 3, 4, 5]},  # 1 to 5
        "order_id": {"type": "string", "pattern": "^A-[0-9]{4}$"},  # e.g. A-1001
    },
    "required": ["sku", "quantity", "order_id"],  # all three, always
    "additionalProperties": False,  # no extra keys
}
# What the tool does and when to use it; the same text for both versions.
DESCRIPTION = "Reserve units of a SKU for an order. Use it before promising stock."

# NOT STRICT (the one non-strict tool in these samples, kept for contrast): the
# schema is only a hint, so every input has to be checked before it runs.
LOOSE_TOOL = {"name": "reserve_stock", "description": DESCRIPTION,
              "strict": False, "input_schema": SCHEMA}
# Step 4 (STRICT): constrained decoding. Valid name, right types, every required field.
STRICT_TOOL = {**LOOSE_TOOL, "strict": True}


# Step 2: the checks the non-strict loop must run on every input before using it.
def validate(args: dict) -> list[str]:
    """What you must check yourself when strict is off."""
    props = SCHEMA["properties"]
    # Every required field present, and no keys the schema doesn't know.
    problems = [f"missing {k}" for k in SCHEMA["required"] if k not in args]
    problems += [f"unknown field {k}" for k in args if k not in props]
    # sku and order_id: strings that match their patterns.
    for key in ("sku", "order_id"):
        value = args.get(key)  # None if the key is missing
        if key in args and not (isinstance(value, str)
                                and re.match(props[key]["pattern"], value)):
            problems.append(f"{key} {value!r} has the wrong format")
    # quantity: an int from 1 to 5. type() is used because isinstance(True, int) is True.
    qty = args.get("quantity")
    if "quantity" in args and (type(qty) is not int or qty not in range(1, 6)):
        problems.append(f"quantity must be an integer 1 to 5, got {qty!r}")
    return problems  # an empty list means the input is valid


# Step 6: the real work, run only on valid input.
def reserve(args: dict) -> tuple[str, bool]:
    """The real work. Business errors (out of stock) still exist under strict."""
    on_hand = STOCK.get(args["sku"], 0)  # an unknown SKU has none
    # Not enough units: an is_error result Claude can read and react to.
    if on_hand < args["quantity"]:
        return f"Only {on_hand} of {args['sku']} on hand.", True
    # Take the units out of stock and report what was reserved and what's left.
    STOCK[args["sku"]] = on_hand - args["quantity"]
    return json.dumps({"reserved": args, "left": STOCK[args["sku"]]}), False


# The agent loop for one version of the tool. With strict off, each invalid
# input costs a retry, and after max_retries the loop gives up.
def agent(tool: dict, max_retries: int = 2) -> str:
    messages = [{"role": "user", "content": GOAL}]  # the history starts with the goal
    retries = 0  # invalid inputs so far
    for _ in range(6):  # at most 6 turns
        # Step 1: Claude sees the goal and the tool, and calls reserve_stock.
        response = client.messages.create(
            model=MODEL, max_tokens=16000, tools=[tool], messages=messages
        )
        messages.append({"role": "assistant", "content": response.content})  # keep its turn
        # A cut-off or refused turn can't be trusted to continue.
        if response.stop_reason in ("max_tokens", "refusal"):
            raise RuntimeError(f"stopped early: {response.stop_reason}")
        # Step 8: no tool call means Claude is done; return its confirmation.
        if response.stop_reason != "tool_use":
            return "".join(b.text for b in response.content if b.type == "text")
        # Handle each tool call in this turn and collect one result per call.
        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue  # skip text blocks
            # VALIDATE-AND-RETRY: only needed when strict is off.
            # Step 2 runs validate(). Step 5: strict skips it, the input is already valid.
            problems = [] if tool["strict"] else validate(block.input)
            if problems:
                # Step 3: invalid input costs a retry, up to max_retries.
                retries += 1  # one more invalid input
                if retries > max_retries:
                    raise RuntimeError(f"gave up after {max_retries} retries")
                # Tell Claude what's wrong, as an is_error result, so it can fix the input.
                output, failed = "Invalid input: " + "; ".join(problems), True
            else:
                output, failed = reserve(block.input)  # Step 6: reserve, or out of stock
            print(f"  {block.name}({json.dumps(block.input)}) -> {output}")  # show each call
            # Step 7: the result goes back; is_error tells Claude whether the call failed.
            results.append({"type": "tool_result", "tool_use_id": block.id,
                            "content": output, "is_error": failed})
        messages.append({"role": "user", "content": results})  # ↺ step 1
    raise RuntimeError("no answer after 6 turns")


# Show what validation catches, then run the agent with each version of the tool.
if __name__ == "__main__":
    # A typical bad call: a bad sku, quantity as a string, an extra key, no order_id.
    print("What the non-strict loop has to catch, e.g. for a typical bad call:")
    for problem in validate({"sku": "seven", "quantity": "2", "note": "rush"}):
        print("  -", problem)
    # The same goal, with strict off and then on.
    for tool in (LOOSE_TOOL, STRICT_TOOL):
        print(f"\nstrict={tool['strict']}:")
        print(" ", agent(tool))
