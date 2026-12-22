"""
Topic 3.10 · Tool use for structured data extraction and validation loops
Domain 3 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - Using a tool's input_schema as the extraction format: Claude "calls"
    record_invoice(...) and the arguments ARE the extracted data.
  - Getting the call reliably on current models: forced tool_choice
    ({"type": "tool"} / {"type": "any"}) returns 400 on Opus 5.6, so use
    tool_choice auto + an explicit instruction + "strict": true.
  - The validation loop: check the arguments in code, and if a business
    rule fails, send a tool_result with is_error=true explaining what is
    wrong, and let the model correct itself. Cap the retries.
  - When to prefer plain structured outputs (3.9) instead.

KEY IDEAS
  - strict: true guarantees the arguments match the schema (types, enums,
    required). It cannot check that line items add up to the total; your
    code does that, and the error message tells the model exactly what to fix.
  - Only run tool calls when stop_reason == "tool_use".
  - Retry with the specific error, not "try again". Escalate to a human
    after N failed rounds (topic 1.14).
  - Distractors: "retry the same request until it passes" (no new
    information, same mistake); "raise temperature on retry"; "drop the
    failed field silently".

RUN
  python 10_extraction_with_tools.py --offline   # scripted model: wrong total, then fixed
  python 10_extraction_with_tools.py
"""
import os
import sys

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")
MAX_ROUNDS = 3

INVOICE_TEXT = """INVOICE 2026-118 from Northwind Supplies, dated 2026-11-30.
2 x Desk lamp @ 40.00 ; 3 x Cable kit @ 15.50. Total due: 126.50 EUR."""

# ---------------------------------------------------------------------------
# The extraction tool. The schema is the contract for the data.
# "strict": True plus additionalProperties false and full "required" lists
# makes the API enforce it, so code never sees a missing key or a string
# where a number should be.
# ---------------------------------------------------------------------------
RECORD_INVOICE = {
    "name": "record_invoice",
    "description": "Record one supplier invoice exactly as written in the document. "
                   "Call this once you have read every line item.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "invoice_number": {"type": "string"},
            "supplier": {"type": "string"},
            "currency": {"type": "string", "enum": ["EUR", "USD", "GBP"]},
            "lines": {"type": "array", "items": {
                "type": "object",
                "properties": {"item": {"type": "string"},
                               "qty": {"type": "integer"},
                               "unit_price": {"type": "number"}},
                "required": ["item", "qty", "unit_price"],
                "additionalProperties": False}},
            "total": {"type": "number"},
        },
        "required": ["invoice_number", "supplier", "currency", "lines", "total"],
        "additionalProperties": False,
    },
}


def business_errors(args: dict) -> list[str]:
    # -----------------------------------------------------------------------
    # Rules a schema cannot express. Each message says what is wrong AND what
    # the numbers are, so the model's next attempt has new information.
    # -----------------------------------------------------------------------
    errors = []
    line_sum = round(sum(l["qty"] * l["unit_price"] for l in args["lines"]), 2)
    if abs(line_sum - args["total"]) > 0.01:
        errors.append(f"line items sum to {line_sum} but total is {args['total']}; "
                      "re-read the quantities and prices")
    if not args["lines"]:
        errors.append("no line items recorded")
    return errors


def scripted_model():
    # Offline stand-in: first attempt misreads the quantity of lamps, second fixes it.
    yield {"invoice_number": "2026-118", "supplier": "Northwind Supplies", "currency": "EUR",
           "lines": [{"item": "Desk lamp", "qty": 1, "unit_price": 40.0},
                     {"item": "Cable kit", "qty": 3, "unit_price": 15.5}], "total": 126.5}
    yield {"invoice_number": "2026-118", "supplier": "Northwind Supplies", "currency": "EUR",
           "lines": [{"item": "Desk lamp", "qty": 2, "unit_price": 40.0},
                     {"item": "Cable kit", "qty": 3, "unit_price": 15.5}], "total": 126.5}


def run_offline() -> dict | None:
    attempts = scripted_model()
    for round_no in range(1, MAX_ROUNDS + 1):
        args = next(attempts)
        errors = business_errors(args)
        print(f"round {round_no}: {'OK' if not errors else errors}")
        if not errors:
            return args
    return None


def run_live() -> dict | None:
    import anthropic

    client = anthropic.Anthropic()
    messages = [{"role": "user", "content":
                 f"<document>\n{INVOICE_TEXT}\n</document>\n\n"
                 "Extract this invoice by calling record_invoice. Do not answer in text."}]
    for round_no in range(1, MAX_ROUNDS + 1):
        # -------------------------------------------------------------------
        # tool_choice auto (forced choice is rejected on current models); the
        # instruction above names the tool, and strict keeps arguments valid.
        # -------------------------------------------------------------------
        resp = client.messages.create(model=MODEL, max_tokens=4096, tools=[RECORD_INVOICE],
                                      tool_choice={"type": "auto"}, messages=messages)
        if resp.stop_reason != "tool_use":
            print("model did not call the tool:", resp.stop_reason)
            return None
        call = next(b for b in resp.content if b.type == "tool_use")
        errors = business_errors(call.input)
        print(f"round {round_no}: {'OK' if not errors else errors}")
        if not errors:
            return call.input
        # -------------------------------------------------------------------
        # The validation loop: echo the assistant turn, then return a
        # tool_result with is_error=True carrying the specific problems.
        # -------------------------------------------------------------------
        messages.append({"role": "assistant", "content": resp.content})
        messages.append({"role": "user", "content": [{
            "type": "tool_result", "tool_use_id": call.id, "is_error": True,
            "content": "Validation failed: " + "; ".join(errors)}]})
    print("giving up after", MAX_ROUNDS, "rounds; route to a human reviewer")
    return None


if __name__ == "__main__":
    offline = "--offline" in sys.argv or not os.environ.get("ANTHROPIC_API_KEY")
    print("result:", run_offline() if offline else run_live())
