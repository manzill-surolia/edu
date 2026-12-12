"""4C.04 · Using Tool Definitions to Extract Structured Data

Problem: Supplier documents arrive as invoices or credit notes, and each kind
needs a differently shaped record. A single fixed output schema can't choose
between the two shapes, and a credit note recorded as an invoice makes the shop
pay money it is owed.

Solution: Two strict extraction tools, record_invoice and record_credit_note.
Claude reads each supplier document and calls the one that fits, and strict tool
use guarantees the input matches that tool's schema. The tool input is the
extracted data, so nothing runs and no tool_result goes back. tool_choice stays
auto, so the code checks for exactly one call and tries once more if it doesn't
get one. A short contrast extracts the same invoice with output_config.format,
which suits a single fixed shape.

Flow:
  Each try: send document and tools -> check stop_reason -> count tool calls -> not one? retry ↺
  One call: tool name gives the kind -> tool input is the data -> compare with expected tool
  Format:   same invoice -> output_config.format -> check stop_reason -> parse the JSON

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: json prints the extracted data and parses the format-path reply.
import json

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()


# Builds a closed object schema where every property is required.
def obj(props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props),
            "additionalProperties": False}


# Reusable field schemas; the descriptions pin down the date and currency formats.
STR = {"type": "string"}
DATE = {"type": "string", "format": "date", "description": "ISO 8601, YYYY-MM-DD."}
CURRENCY = {"type": "string", "description": "ISO 4217 code, e.g. EUR."}
# One invoice line: what was bought, how many, at what net price.
LINE = obj({"sku": STR, "quantity": {"type": "integer"},
            "unit_price": {"type": "number", "description": "Excluding tax."}})
# An invoice: what we owe, line by line.
INVOICE = obj({"supplier": STR, "invoice_number": STR, "invoice_date": DATE,
               "currency": CURRENCY, "lines": {"type": "array", "items": LINE},
               "net_total": {"type": "number", "description": "Excluding tax."}})
# A credit note: what the supplier gives back on an earlier invoice, and why.
CREDIT_NOTE = obj({"supplier": STR, "credit_note_number": STR, "credit_date": DATE,
                   "original_invoice": {"type": "string", "description":  # the link
                                        "Number of the invoice being credited."},
                   "currency": CURRENCY, "reason": STR,
                   "amount": {"type": "number", "description":  # the sign is fixed
                              "Amount credited, excluding tax, as a positive number."}})

# STRICT TOOL USE: the input Claude sends is guaranteed to match input_schema.
# One tool per document shape; the descriptions tell Claude when to pick each.
TOOLS = [
    {"name": "record_invoice", "strict": True, "input_schema": INVOICE,  # invoices
     "description": "Record a supplier invoice, a bill asking us to pay. Use it "
     "when the document is an invoice."},
    {"name": "record_credit_note", "strict": True, "input_schema": CREDIT_NOTE,  # credits
     "description": "Record a supplier credit note, which lowers what we owe on an "
     "earlier invoice. Use it when the document is a credit note."},
]
# The system prompt names both tools and says why picking the right one matters.
SYSTEM = ("You record supplier documents for accounts payable. For each document, "
          "call exactly one tool: record_invoice for an invoice, record_credit_note "
          "for a credit note. A credit note recorded as an invoice makes us pay money "
          "we are owed, so look at what the document does, not only its layout.")  # why

# One sample of each kind, keyed by the tool that should record it.
DOCUMENTS = {  # expected tool -> document
    "record_invoice": """Lumen Parts GmbH          Invoice INV-2041, 28.09.2026
SKU-7  Lamp shade, linen   40 x 12,50   500,00
SKU-9  Lamp cable, 2 m     40 x  3,00   120,00
Net EUR 620,00   VAT 19% 117,80   Total EUR 737,80""",  # asks us to pay
    "record_credit_note": """Lumen Parts GmbH      Credit note CN-0312, 01.10.2026
Re: invoice INV-2041. 4 x SKU-7 lamp shade returned, damaged in transit.
Credited: 4 x 12,50 = EUR 50,00 (excl. VAT)""",  # lowers what we owe
}


# Steps 1-6: extracts one document with the tools, trying again if the reply doesn't
# hold exactly one tool call.
def extract(document: str, attempts: int = 2) -> tuple[str, dict] | None:
    """(tool name, extracted data), or None when no trustworthy call came back."""
    messages = [{"role": "user", "content": f"<document>\n{document}\n</document>"}]
    for attempt in range(1, attempts + 1):  # ↺ back to step 1 after a bad attempt
        # Step 1: send the document with both tools.
        # tool_choice stays auto: forcing a tool is a 400 on Opus 5.5 (see 2A.10),
        # so the system prompt names the tools and the code checks for the call.
        response = client.messages.create(
            model=MODEL, max_tokens=16000, system=SYSTEM, tools=TOOLS,  # both tools
            messages=messages,
        )
        # Step 2: a cut-off or refused turn: even a tool_use block in it is not trusted.
        if response.stop_reason in ("max_tokens", "refusal"):
            print(f"    {response.stop_reason}: tool input not trusted")
            return None
        calls = [b for b in response.content if b.type == "tool_use"]  # Step 3: count
        if len(calls) == 1:
            # Steps 5-6: the tool name says which kind of document it is, and the
            # input IS the extracted data, a dict that fits the schema. No loop
            # and no tool_result: those only matter to continue the conversation,
            # and this extraction is finished.
            return calls[0].name, calls[0].input
        # Step 4: zero calls, or more than one: say so and retry while attempts remain.
        print(f"    attempt {attempt}: {len(calls)} tool calls, expected one")
    return None  # no attempt gave exactly one call


# Steps 9-11: the contrast, the same invoice extracted with output_config.format.
def extract_with_format(document: str) -> dict | None:
    # STRUCTURED OUTPUTS vs TOOLS: with one fixed shape, output_config.format is
    # simpler. Use tools when Claude must choose among shapes (as above) or also act.
    # Step 9: one call, with the invoice schema as the output format.
    response = client.messages.create(
        model=MODEL, max_tokens=16000,
        system="You extract supplier invoices for accounts payable.",
        output_config={"format": {"type": "json_schema", "schema": INVOICE}},  # one shape
        messages=[{"role": "user", "content": f"<document>\n{document}\n</document>"}],
    )
    # Step 10: refusal / max_tokens: the output may not match the schema.
    if response.stop_reason != "end_turn":
        print(f"    {response.stop_reason}: output not trusted")
        return None
    # Step 11: a normal end, so the text is JSON that fits INVOICE.
    return json.loads("".join(b.text for b in response.content if b.type == "text"))


# Extract both documents with the tools, then the invoice again with output_config.format.
if __name__ == "__main__":
    for n, (expected, document) in enumerate(DOCUMENTS.items(), 1):
        print(f"Document {n}:")
        result = extract(document)  # steps 1-6
        # No trustworthy call: a person enters this document by hand.
        if result is None:
            print("    no extraction: route to manual entry")
            continue
        # Step 7: did Claude pick the tool this document needs?
        tool, data = result
        check = "ok" if tool == expected else f"expected {expected}"
        print(f"    {tool} ({check}): {json.dumps(data)[:70]}...")
    # Step 8: the same invoice through the structured-output path.
    print("Invoice via output_config.format:")
    data = extract_with_format(DOCUMENTS["record_invoice"])
    if data is not None:  # None when the reply wasn't trusted
        print(f"    {json.dumps(data)[:80]}...")
