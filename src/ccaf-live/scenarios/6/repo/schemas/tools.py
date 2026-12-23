"""
S6.1 · The strict tools Claude records a document with

Nothing "runs" when Claude calls one of these. The schema describes the record we want, and the call's input is that
record. Both designs are common, and to_record() gives both the same shape:

  BY_TYPE      one tool per document type: Claude's choice of tool tells you the type
  RECORD_TOOL  one tool for every type, with a doc_type field: one schema to test, batch and route
"""

from __future__ import annotations

from schemas.fields import FIELDS, TEXT, obj


def strict_tool(name: str, description: str, **fields: dict) -> dict:
    """strict: true makes the API hold the tool's input to the schema."""
    return {"name": name, "description": description, "strict": True, "input_schema": obj(**fields)}


def without(*names: str) -> dict[str, dict]:
    return {name: schema for name, schema in FIELDS.items() if name not in names}


# Step 1: One tool per document type, each with only the fields that type has. The description says what
# kind of document it is for, because that is what Claude chooses by. record_other keeps a pro forma from
# being forced into one of the first two. It is short because a person takes that document, and because Claude 5.5
# and earlier allow 16 nullable fields per request, all strict tools together: the first two use them all.
BY_TYPE = [
    strict_tool("record_invoice", "Record a supplier invoice: a request for payment.",
                **without("doc_type", "doc_type_detail")),
    strict_tool("record_receipt", "Record a till or card receipt: proof that a purchase was already paid.",
                **without("doc_type", "doc_type_detail", "due_date", "po_number")),
    strict_tool("record_other", "Record a document that is neither an invoice nor a receipt, such as a pro forma.",
                doc_type_detail=TEXT, vendor=TEXT, currency=FIELDS["currency"]),
]

# One tool for every type. The pages from S6.2 on use this one.
ONE_RECORD = "Record one purchase document. Use null for anything it doesn't state."
RECORD_TOOL = strict_tool("record_document", ONE_RECORD, **FIELDS)

# The same record, plus a confidence for each field where a mistake pays the wrong person or amount. Everything on
# its way to the ledger uses this one (S6.5, S6.6).
GATED = ("vendor", "document_number", "total")
CONFIDENCE = obj(**{name: {"type": "number"} for name in GATED}) | {
    "description": "For each field, 0 to 1: how sure you are that the value matches the document."}
CONFIDENT_TOOL = strict_tool("record_document", ONE_RECORD, **FIELDS, confidence=CONFIDENCE)


def to_record(call) -> dict:
    """The one shape every other folder works with. A tool made for one type gives that type by its name, and
    null for the fields it doesn't have."""
    named = {} if call.name == RECORD_TOOL["name"] else {"doc_type": call.name.removeprefix("record_")}
    return dict.fromkeys(FIELDS) | {"lines": []} | named | call.input
