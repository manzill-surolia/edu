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


# The three tools the model may call to record a document, one per document type.
# Called as extract(client, as_document(read_document(doc_id)), BY_TYPE, log=say)
# in extraction/extract.py, which sends them as the "tools" list of the request.

#   Good practice: have the model return structured data by calling a tool with a JSON schema, and set strict: true so the tool's input always matches that schema.

#   Bad practice: asking for the record as free text and parsing it: field names and formats drift from one reply to the next, and nothing holds them to one shape.

# Step 1:

# BY_TYPE: one strict tool per type, its name giving doc_type; a receipt has no due_date or po_number; record_other is short: the other two use all 16 nullable fields per request (models up to 5.5).
BY_TYPE = [
    strict_tool("record_invoice", "Record a supplier invoice: a request for payment.",
                **without("doc_type", "doc_type_detail")),
    strict_tool("record_receipt", "Record a till or card receipt: proof that a purchase was already paid.",
                **without("doc_type", "doc_type_detail", "due_date", "po_number")),
    strict_tool("record_other", "Record a document that is neither an invoice nor a receipt, such as a pro forma.",
                doc_type_detail=TEXT, vendor=TEXT, currency=FIELDS["currency"]),
]

# ONE_RECORD is the description of the one tool for every type, which every program after extraction/extract.py uses.
ONE_RECORD = "Record one purchase document. Use null for anything it doesn't state."

# RECORD_TOOL is that tool, record_document, with every field of FIELDS (`**` passes the dict as named arguments).
RECORD_TOOL = strict_tool("record_document", ONE_RECORD, **FIELDS)

# GATED names the fields where a mistake pays the wrong person or amount; the model gives a confidence for each.
GATED = ("vendor", "document_number", "total")

# CONFIDENCE is an object with a number for each GATED field (the braces are a short for loop), and `| {...}` adds its description: 0 to 1, how sure the model is.
CONFIDENCE = obj(**{name: {"type": "number"} for name in GATED}) | {
    "description": "For each field, 0 to 1: how sure you are that the value matches the document."}

# CONFIDENT_TOOL is the same record plus that confidence; everything on its way to the ledger uses it (batch/nightly.py, review/routing.py).
CONFIDENT_TOOL = strict_tool("record_document", ONE_RECORD, **FIELDS, confidence=CONFIDENCE)


def to_record(call) -> dict:
    """The one shape every other folder works with. A tool made for one type gives that type by its name, and
    null for the fields it doesn't have."""
    named = {} if call.name == RECORD_TOOL["name"] else {"doc_type": call.name.removeprefix("record_")}
    return dict.fromkeys(FIELDS) | {"lines": []} | named | call.input
