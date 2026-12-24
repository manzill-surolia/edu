"""
The strict tools Claude records a document with.

Nothing "runs" when Claude calls one of these.
  - The schema describes the record we want; the call's input is it.
  - Both designs are common; to_record() gives both the same shape.

  BY_TYPE      one tool per document type: the tool chosen gives the type
  RECORD_TOOL  one tool for every type, with a doc_type field:
               one schema to test, batch and route
"""

from __future__ import annotations

from schemas.fields import FIELDS, TEXT, obj


def strict_tool(name: str, description: str, **fields: dict) -> dict:
    """strict: true makes the API hold the tool's input to the schema."""
    return {"name": name, "description": description, "strict": True, "input_schema": obj(**fields)}


def without(*names: str) -> dict[str, dict]:
    return {name: schema for name, schema in FIELDS.items() if name not in names}


# The three tools Claude may call to record a document, one per document type.
# Called as extract(client, as_document(read_document(doc_id)), BY_TYPE, log=say)
# in extraction/extract.py, which sends them as the "tools" list of the request.
# Step 1: Define extraction tools with JSON schemas as input parameters, one strict tool per document type.
#
#   Claude doesn't write the record as free text here: it "calls" a tool, and what it passes in is the record, so the JavaScript Object Notation (JSON) schemas of these tools are the shape of every record. Claude picks a tool by its description, so the pick tells us the type as well: Kestrel Bearings' bill goes to record_invoice, a hardware shop's till slip to record_receipt.
#
#   Good practice: have Claude return structured data by calling a tool with a JSON schema, and set strict: true so the tool's input always matches that schema.
#   Bad practice: asking for the record as free text and parsing it: field names and formats drift from one reply to the next, and nothing holds them to one shape.
#
#   So we write three strict tools (the API holds Claude's input to the schema), one for invoices, one for receipts and a short record_other for anything else, such as a pro forma: strict_tool(name, description, **fields) builds each one.
BY_TYPE = [
    # An invoice asks to be paid: it gets every field but doc_type and doc_type_detail, because the tool's name already gives the type.
    strict_tool("record_invoice", "Record a supplier invoice: a request for payment.",
                **without("doc_type", "doc_type_detail")),
    # A receipt is proof that it was already paid, so without(...) also leaves out due_date and po_number.
    strict_tool("record_receipt", "Record a till or card receipt: proof that a purchase was already paid.",
                **without("doc_type", "doc_type_detail", "due_date", "po_number")),
    # record_other keeps a pro forma out of the first two. It is short: a person takes that document, and Claude 5.5 and earlier allow 16 nullable fields per request, which the first two use.
    strict_tool("record_other", "Record a document that is neither an invoice nor a receipt, such as a pro forma.",
                doc_type_detail=TEXT, vendor=TEXT, currency=FIELDS["currency"]),
]

# One tool for every type. Every program after extraction/extract.py uses it.
ONE_RECORD = "Record one purchase document. Use null for anything it doesn't state."
RECORD_TOOL = strict_tool("record_document", ONE_RECORD, **FIELDS)

# The same record, plus a confidence for each field where a mistake pays
# the wrong person or amount. Everything on its way to the ledger uses it
# (batch/nightly.py, review/routing.py).
GATED = ("vendor", "document_number", "total")
CONFIDENCE = obj(**{name: {"type": "number"} for name in GATED}) | {
    "description": "For each field, 0 to 1: how sure you are that the value matches the document."}
CONFIDENT_TOOL = strict_tool("record_document", ONE_RECORD, **FIELDS, confidence=CONFIDENCE)


def to_record(call) -> dict:
    """The one shape every other folder works with. A tool made for one type gives that type by its name, and
    null for the fields it doesn't have."""
    named = {} if call.name == RECORD_TOOL["name"] else {"doc_type": call.name.removeprefix("record_")}
    return dict.fromkeys(FIELDS) | {"lines": []} | named | call.input
