"""4C.02 · Schema Design for Reliable Extraction

Problem: A supplier invoice is extracted for accounts payable, and it shows no
due date and no PO number. A bare field name such as "amount" leaves open tax,
currency and "12,50" vs 12.5. How the schema handles a missing field decides
what the payment scheduler downstream does with the result: a missing key can't
say whether the invoice lacks it or the model left it out, and a default value
looks exactly like a real one. Nullable and optional fields also count against
the per-request budgets of strict schemas.

Solution: A supplier-invoice schema with precise field descriptions (format,
unit, what is included), an enum, and required, nullable and optional fields.
Three missing-data strategies for due_date and po_number (null, omit, default)
are compared: each schema's optional and union-typed parameters are counted,
the invoice is extracted with it, and a payment scheduler shows what it does
with each result. Only null says "not on the invoice" explicitly.

Flow:
  Each strategy: build the schema -> count budget use -> extract the invoice -> schedule payment ↺
  Null:          due_date comes back null -> hold, ask the supplier
  Omit:          due_date key left out -> hold, but only by guessing
  Default:       invoice date filled in -> paid on it, unflagged

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json parses the extracted invoice.
import json

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# The input: a German-format invoice ("12,50", "28.09.2026") with no due date and no PO.
INVOICE = """Lumen Parts GmbH, Industriestr. 4, 70173 Stuttgart
Invoice INV-2041                     Date: 28.09.2026
Bill to: Example Shop Ltd

SKU-7   Lamp shade, linen    40 x 12,50   500,00
SKU-9   Lamp cable, 2 m      40 x  3,00   120,00
Net 620,00    VAT 19% 117,80    Total EUR 737,80"""  # no due date, no PO number

# PRECISE DESCRIPTIONS: say the format, the unit and what is included, not just
# the name. "amount" alone leaves open tax, currency and "12,50" vs 12.5.
LINE = {  # the schema for one invoice line
    "type": "object",
    "properties": {
        "sku": {"type": "string", "description": "Our SKU as printed, e.g. SKU-7."},
        "quantity": {"type": "integer", "description": "Units invoiced."},  # a count
        "unit_price": {"type": "number", "description": "Price per unit in the "
                       "invoice currency, excluding tax, as a number (12.5)."},
    },
    "required": ["sku", "quantity", "unit_price"],  # all three, on every line
    "additionalProperties": False,  # no other keys
}
# The top-level fields every version of the schema shares. All of them are required.
BASE = {
    "document_type": {"type": "string", "enum": ["invoice", "credit_note"]},  # ENUM
    "supplier": {"type": "string", "description": "Legal name as printed."},
    "invoice_number": {"type": "string", "description": "As printed."},
    "invoice_date": {"type": "string", "format": "date",  # a real date, not "28.09.2026"
                     "description": "ISO 8601 date, YYYY-MM-DD."},
    "currency": {"type": "string", "description": "ISO 4217 code, e.g. EUR."},
    "net_total": {"type": "number", "description": "Total in the invoice "
                  "currency, excluding tax."},  # net, so the VAT is never mixed in
    "tax_total": {"type": "number", "description": "Tax in the invoice currency."},
    "lines": {"type": "array", "items": LINE},  # one LINE per invoice row
}
# The descriptions of the two fields that may be missing; each strategy adds an ending.
DUE = "Payment due date, ISO 8601 (YYYY-MM-DD)."
PO = "Our purchase order number, e.g. PO-5512."


# Step 1: builds the schema for one missing-data strategy (null, omit or default).
def invoice_schema(strategy: str) -> dict:
    """The same schema with one of three strategies for the two fields that may be
    missing: due_date and po_number."""
    props, required = dict(BASE), list(BASE)  # REQUIRED: every invoice has these
    if strategy == "null":
        # NULL: nullable and still required, so "not on the invoice" is explicit.
        # Both union forms count against the budget of 16 (see below).
        props["due_date"] = {"anyOf": [{"type": "string", "format": "date"},
                                       {"type": "null"}], "description": DUE +  # anyOf
                             " null if the invoice shows none."}
        props["po_number"] = {"type": ["string", "null"],  # a list of types
                              "description": PO + " null if the invoice shows none."}
        required += ["due_date", "po_number"]  # required, so null must be sent
    elif strategy == "omit":
        # OMIT: optional (not in required). Downstream, a missing key cannot say
        # whether the invoice lacks it or the model left it out.
        props["due_date"] = {"type": "string", "format": "date",
                             "description": DUE + " Leave out if none is shown."}
        props["po_number"] = {"type": "string",  # neither is added to required
                              "description": PO + " Leave out if none is shown."}
    else:
        # DEFAULT: a stand-in value looks exactly like a real one. The dangerous one.
        props["due_date"] = {"type": "string", "format": "date", "description":
                             DUE + " Use the invoice date if none is shown."}
        props["po_number"] = {"type": "string", "description":  # "" stands for none
                              PO + " Use an empty string if none is shown."}
        required += ["due_date", "po_number"]  # required, so a value always comes back
    return {"type": "object", "properties": props, "required": required,
            "additionalProperties": False}  # the full strict schema


# Step 2: counts what one schema spends of the per-request budgets.
def budget(schema: dict) -> tuple[int, int]:
    """(optional, union-typed) parameters in one schema. Across all strict schemas
    in a request the documented limits are 24 optional and 16 union-typed
    parameters, so nullable and optional fields are not free on a wide schema."""
    props = schema.get("properties", {})
    optional = len(set(props) - set(schema.get("required", [])))  # not in required
    union = sum("anyOf" in p or isinstance(p.get("type"), list) for p in props.values())
    # Nested objects (and array items) count too: add their totals.
    for p in props.values():
        sub = p.get("items", p)  # an array's item schema, or the property itself
        if "properties" in sub:
            o, u = budget(sub)  # the nested object's own counts
            optional, union = optional + o, union + u
    return optional, union


# Step 3: one extraction with the given schema; None when the reply can't be trusted.
def extract(schema: dict) -> dict | None:
    # Structured output with this strategy's schema; the invoice goes in tags as data.
    response = client.messages.create(
        model=MODEL, max_tokens=16000,
        system="You extract data from supplier invoices for accounts payable.",
        output_config={"format": {"type": "json_schema", "schema": schema}},  # constrained
        messages=[{"role": "user", "content": f"<invoice>\n{INVOICE}\n</invoice>"}],
    )
    if response.stop_reason != "end_turn":  # refusal / max_tokens: may not match
        print(f"  no extraction: stop_reason {response.stop_reason}")
        return None
    # A normal end: the text is JSON that matches the schema.
    return json.loads("".join(b.text for b in response.content if b.type == "text"))


# Step 4: the downstream consumer. Each strategy's result lands in a different branch.
def schedule_payment(invoice: dict) -> str:
    """The downstream consumer: what accounts payable does with the result."""
    # Steps 7-8 (OMIT): the key is missing, so the scheduler can only guess why.
    if "due_date" not in invoice:
        return "hold: due_date key missing (not on the invoice, or skipped?)"
    # Steps 5-6 (NULL): an explicit "not on the invoice", so ask the supplier.
    if invoice["due_date"] is None:
        return "hold: no due date on the invoice, ask the supplier for terms"
    # Steps 9-10 (DEFAULT): a defaulted date lands here too: paid on that date, and
    # nobody is told.
    return f"pay on {invoice['due_date']}"


# Run each strategy on the same invoice and compare what the scheduler does.
if __name__ == "__main__":
    # Expected with Claude: null -> hold, with an explicit reason; omit -> hold, but
    # only by guessing; default -> "pay on 2026-09-28", the invoice date, unflagged.
    for strategy in ("null", "omit", "default"):  # ↺ one pass per strategy
        schema = invoice_schema(strategy)  # Step 1: build the schema
        optional, union = budget(schema)  # Step 2: count budget use
        print(f"{strategy}: {optional} optional, {union} union-typed parameters")
        invoice = extract(schema)  # Step 3: extract the invoice
        if invoice is None:  # no trustworthy reply: nothing to schedule
            continue
        # Show what came back for the two fields that may be missing.
        print(f"  due_date={invoice.get('due_date', '<missing>')!r} "
              f"po_number={invoice.get('po_number', '<missing>')!r} "
              f"net_total={invoice['net_total']} {invoice['currency']}")
        print(f"  scheduler: {schedule_payment(invoice)}")  # Step 4: schedule payment
