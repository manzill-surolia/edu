"""5B.05 · The Silent Bug — When 'Nothing' Is Ambiguous

Problem: A support agent asks whether customer C-2087 has any orders. A raw tool
returns [] whether the customer really has no orders, the call was denied, or
the backend timed out. Claude can't tell these apart, so it confidently reports
"no orders": a silent false negative.

Solution: Wrap the tool so it returns a status from a fixed set (ok, empty,
not_found, access_denied, error, partial) with a plain-language meaning that
says what Claude may conclude, such as "orders may still exist". Three backend
states are run through both versions, and Claude's answers are compared.

Flow:
  Raw tool:     backend fails or finds nothing -> [] either way -> Claude says no orders
  Wrapped tool: call the backend -> status and meaning per outcome -> Claude answers from the status
  Compare:      three backend states -> raw tool, then wrapped -> print both answers

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json encodes the tool results.
import json

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# THE STATUS ENUM: every outcome the wrapped tool may report.
STATUSES = ("ok", "empty", "not_found", "access_denied", "error", "partial")


# A fake orders backend that can be put into one of three states.
class Backend:
    # state: "denied", "timeout", or anything else for a customer with no orders.
    def __init__(self, state: str) -> None:
        self.state = state

    # Looks up a customer's orders: raises when denied or timed out, else finds none.
    def orders(self, customer_id: str) -> list[dict]:
        if self.state == "denied":  # this role isn't allowed to read these orders
            raise PermissionError("403: the support role can't read EU orders")
        if self.state == "timeout":  # the database didn't answer in time
            raise TimeoutError("orders-db did not answer in 5 s")
        return []  # the customer genuinely has no orders


# The raw tool: any failure is caught and turned into an empty list.
def raw_tool(backend: Backend, customer_id: str) -> str:
    try:
        return json.dumps(backend.orders(customer_id))  # Step 1: [] when there are none
    except Exception:
        return "[]"  # Step 2 (THE SILENT BUG): a failure dressed up as "no results"


# The wrapped tool: every outcome becomes a status plus a meaning Claude can rely on.
def wrapped_tool(backend: Backend, customer_id: str) -> str:
    """STATUS ENUM: every outcome says what happened and what it means."""
    try:
        rows = backend.orders(customer_id)  # Step 4: call the backend
        # Step 5: found or empty, the search completed either way.
        status, meaning = ("ok", "Orders found.") if rows else (
            "empty", "The search completed. This customer has no orders.")
    except PermissionError as e:
        # Step 5: denied is not "none"; orders may still exist.
        rows, status = [], "access_denied"
        meaning = f"Not allowed to search ({e}). Orders may still exist."
    except TimeoutError as e:
        # Step 5: a failed search is not "none" either, so suggest a retry.
        rows, status = [], "error"
        meaning = f"The search failed ({e}). Orders may still exist; retry later."
    assert status in STATUSES  # only statuses from the fixed set
    # The result always carries the status, its meaning, the orders and the query.
    return json.dumps({"status": status, "meaning": meaning, "orders": rows,
                       "customer_id": customer_id})


# The tool definition Claude sees. Both versions share it, so only the results differ.
TOOLS = [{"name": "find_orders", "description": "List a customer's orders.",
          "strict": True,  # Claude's input must match the schema exactly
          "input_schema": {"type": "object",
                           "properties": {"customer_id": {"type": "string"}},
                           "required": ["customer_id"], "additionalProperties": False}}]


# Asks Claude the question with one version of the tool, running the tool loop.
def ask(tool, backend: Backend) -> str:
    messages = [{"role": "user", "content": "Does customer C-2087 have any orders "
                 "with us? Answer in one sentence."}]
    for _ in range(4):  # at most 4 turns
        # Steps 3 and 6: Claude reads the tool results so far, then answers or calls again.
        response = client.messages.create(model=MODEL, max_tokens=4000, tools=TOOLS,
                                          output_config={"effort": "low"},
                                          messages=messages)
        messages.append({"role": "assistant", "content": response.content})  # history
        if response.stop_reason != "tool_use":  # no tool call: this is the answer
            return "".join(b.text for b in response.content if b.type == "text")
        # Run each find_orders call through this version of the tool.
        messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": b.id,
             "content": tool(backend, b.input["customer_id"])}  # raw [] or the envelope
            for b in response.content if b.type == "tool_use"]})
    return "(no answer)"  # the turn limit ran out


# Each backend state through both tools, so the answers can be compared.
if __name__ == "__main__":
    for state in ("really none", "denied", "timeout"):  # Step 7: three backend states
        print(f"\nbackend state: {state}")
        # Step 8: the same question with the raw tool, then with the wrapped one.
        for label, tool in (("raw []", raw_tool), ("status enum", wrapped_tool)):
            print(f"  {label:<12} {ask(tool, Backend(state))}")  # Step 9: the answer
    # The point of the comparison.
    print("\nWith the raw tool, all three answers read as 'no orders'; two of them "
          "are false negatives.")
