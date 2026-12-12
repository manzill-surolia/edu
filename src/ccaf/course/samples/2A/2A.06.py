"""2A.06 · Returning Useful Errors from Tools

Problem: When a tool fails with a bare exception or a vague error, Claude can't
tell what went wrong or what to try next. Here the customer gives an order id
that doesn't exist (A-1009), and an unhelpful error leaves Claude to give up or
guess.

Solution: Every tool failure comes back in the same envelope: a stable code, a
clear message, the input that failed and a suggested next action, sent as JSON
with is_error True. In the demo Claude asks for an order that does not exist;
the ORDER_NOT_FOUND error tells it to search by email, and it recovers.

Flow:
  Each turn:  Claude calls a tool -> code runs it -> result back to Claude ↺
  On failure: raise ToolError -> wrap it in the envelope -> send with is_error
  Recovery:   Claude reads suggested_action -> search_orders by email -> answer with real orders

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json encodes tool results and error envelopes.
import json

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# Stand-in orders, both placed with jo@example.com. A-1009, the id the customer
# gives, isn't here.
ORDERS = {  # order id -> order
    "A-1002": {"email": "jo@example.com", "status": "shipped", "eta": "2026-10-06"},
    "A-1004": {"email": "jo@example.com", "status": "delivered", "eta": None},
}


# Builds one strict tool definition with a single, documented string input.
def tool(name: str, description: str, param: str, doc: str) -> dict:
    return {
        "name": name, "description": description, "strict": True,
        # The input: one required string, with an example in its description.
        "input_schema": {
            "type": "object",
            "properties": {param: {"type": "string", "description": doc}},  # the one input
            "required": [param],
            "additionalProperties": False,  # reject any extra keys
        },
    }


# Two tools. search_orders is the way out when an order id turns out to be wrong.
TOOLS = [
    tool("get_order", "Look up one order by id. Returns its status and ETA.",
         "order_id", "e.g. A-1002"),  # fails for an unknown id
    tool("search_orders", "List the order ids placed with a customer's email.",
         "customer_email", "e.g. jo@example.com"),  # the recovery path
]


# The exception a tool raises for a failure Claude can act on. It carries what
# the error envelope needs: a code, a message and a suggested next action.
class ToolError(Exception):
    """A failure the model can act on. Codes are stable: callers may branch on them."""

    # Keep each part separately, so error_envelope() can give each its own field.
    def __init__(self, code: str, message: str, suggested_action: str):
        super().__init__(message)
        self.code, self.message, self.suggested_action = code, message, suggested_action


# Step 2: runs the tool Claude picked. Every failure is a ToolError with a stable
# code and a next step, never a bare exception or an empty result.
def run_tool(name: str, args: dict) -> str:
    # get_order: the order, or ORDER_NOT_FOUND pointing at search_orders.
    if name == "get_order":
        order_id = args.get("order_id", "")
        if order_id not in ORDERS:
            # Step 4: raise ToolError, with a next step that leads to recovery.
            raise ToolError(
                "ORDER_NOT_FOUND", f"No order with id {order_id!r}.",  # code, message
                "Check the id with the customer, or call search_orders with "  # next action
                "their email to list the order ids they really have.")
        return json.dumps({"order_id": order_id, **ORDERS[order_id]})  # found it
    # Step 8: search_orders lists the order ids placed with this email.
    if name == "search_orders":
        email = args.get("customer_email", "").lower()  # compare in lower case
        found = [oid for oid, o in ORDERS.items() if o["email"] == email]
        if not found:
            raise ToolError("NO_ORDERS_FOR_EMAIL", f"No orders for {email!r}.",
                            "Ask the customer which email they ordered with.")  # next action
        return json.dumps({"order_ids": found})
    # A tool name we don't have: the next action lists the ones that exist.
    raise ToolError("UNKNOWN_TOOL", f"There is no tool {name!r}.",
                    f"Use one of {[t['name'] for t in TOOLS]}.")


# Step 5: wraps a ToolError in the error envelope, as JSON Claude can read.
def error_envelope(err: ToolError, args: dict) -> str:
    """ERROR ENVELOPE: code, message, the failed input, and what to do next."""
    return json.dumps({"code": err.code, "message": err.message, "input": args,
                       "suggested_action": err.suggested_action})


# The agent loop. Errors don't stop it: they go back to Claude as results.
def agent(question: str, max_turns: int = 6) -> str:
    messages = [{"role": "user", "content": question}]  # the history starts with the question
    for _ in range(max_turns):  # bounded, so it can't run forever
        # Step 1: Claude reads the history, errors included, and calls a tool.
        response = client.messages.create(
            model=MODEL, max_tokens=16000, tools=TOOLS, messages=messages
        )
        messages.append({"role": "assistant", "content": response.content})  # keep its turn
        # A cut-off or refused turn can't be trusted to continue.
        if response.stop_reason in ("max_tokens", "refusal"):
            raise RuntimeError(f"stopped early: {response.stop_reason}")
        # Step 9: no tool call means Claude has its answer.
        if response.stop_reason != "tool_use":
            return "".join(b.text for b in response.content if b.type == "text")
        # One result per tool call in this turn.
        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue  # skip text blocks
            # Step 2: run the tool. A ToolError becomes the envelope (steps 4-6).
            try:
                output, failed = run_tool(block.name, block.input), False
            except ToolError as err:  # a failure Claude can act on
                output, failed = error_envelope(err, block.input), True
            # Show the act / observe pair, as Claude will see it.
            print(f"  act      {block.name}({json.dumps(block.input)})")
            print(f"  observe  {'ERROR ' if failed else ''}{output}")
            # Steps 3 and 6: the result goes back; is_error flags a failure.
            results.append({"type": "tool_result", "tool_use_id": block.id,
                            "content": output, "is_error": failed})
        # Step 7 happens on the next turn: Claude reads suggested_action and follows it.
        messages.append({"role": "user", "content": results})
    raise RuntimeError(f"no answer after {max_turns} turns")


# The customer gives an order id that doesn't exist; watch Claude recover.
if __name__ == "__main__":
    print(agent("Hi, it's jo@example.com. Where is my order A-1009?"))
