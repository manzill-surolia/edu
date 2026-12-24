"""
The strict tools with which Claude records a document.

Nothing runs when Claude calls one: the call's input is the record.
  - The schema describes the record that Oakrow wants.
  - Every field is required, so a gap is a null that everybody sees,
    never a missing key.
  - misfits() holds a value against a schema in our own code; the API
    does the same for a strict tool.
  - The form of a date isn't checked here: gap() in
    examples/example_desk.py does that before the pay list.
  - METADATA reads only the head of a document, before anything else.
"""

from __future__ import annotations

from jsonschema import Draft202012Validator

TEXT, NUMBER = {"type": "string"}, {"type": "number"}
TEXT_OR_NULL, NUMBER_OR_NULL = {"type": ["string", "null"]}, {"type": ["number", "null"]}
DATE_OR_NULL = {"anyOf": [{"type": "string", "format": "date"}, {"type": "null"}]}  # "date" holds it to YYYY-MM-DD


def shape(**fields: dict) -> dict:
    """An object with exactly these fields. A strict tool needs additionalProperties: false in every object."""
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def strict_tool(name: str, description: str, **fields: dict) -> dict:
    return {"name": name, "description": description, "strict": True, "input_schema": shape(**fields)}


# Step 6: Give the enum a way out: "other", with a detail.
#   Why: the next unknown kind must not be filed under a wrong name.
#   - The record still fits the schema.
#   - The detail says which kind to add to the list one day.
KIND = {
    "kind": {"type": "string", "enum": ["invoice", "credit_note", "other"],
             "description": "invoice: asks for money for goods or work. credit_note: gives money back. other: neither of the two"},
    "kind_detail": TEXT_OR_NULL | {"description": "What the document calls itself, when kind is other. Else null"},
}

# Step 4: Let every value a document may lack be null; keep keys required.
#   Why: a skipped key can't tell "no value" from "overlooked".
#   - Each description says when the value is null.
#   - Claude may skip an optional key; a required one always comes.
VALUES = {
    "supplier": TEXT_OR_NULL | {"description": "The firm that wrote the document"},
    "invoice_number": TEXT_OR_NULL | {"description": "The document's own number, as the supplier writes it"},
    "invoice_date": DATE_OR_NULL | {"description": "The day the document was written"},
    "po_number": TEXT_OR_NULL | {"description": "The shop's order number. null if none is printed"},
    "tax_id": TEXT_OR_NULL | {"description": "The supplier's tax number. null if none is printed"},
    "lines": {"type": "array", "description": "Every row that counts toward the total, tax and transport too",
              "items": shape(what=TEXT, quantity=NUMBER_OR_NULL, price=NUMBER_OR_NULL, amount=NUMBER_OR_NULL)},
    "stated_total": NUMBER_OR_NULL | {"description": "The total as printed, also when it is wrong, before a deposit is taken off"},
    "already_paid": NUMBER_OR_NULL | {"description": "A deposit or a part that is paid. null if the document names none"},
}

SUPPLIER_PAPER = strict_tool(
    "record_supplier_paper", "Records what a supplier wrote about money that is owed: an invoice, a credit note, or another "
    "paper such as a reminder. Not for a purchase that was paid at the till.", **KIND, **VALUES)
RECEIPT = strict_tool(
    "record_receipt", "Records a till or card receipt: the shop has paid already and has the goods. Not for a paper that asks "
    "for money.",
    merchant=TEXT_OR_NULL, receipt_number=TEXT_OR_NULL, receipt_date=DATE_OR_NULL, total=NUMBER_OR_NULL,
    paid_with=TEXT_OR_NULL | {"description": "As printed: cash, or the kind of card. null if it isn't there"})
TOOLS = [SUPPLIER_PAPER, RECEIPT]
METADATA = strict_tool(
    "extract_metadata", "Records only the head of a document: what kind it is, who wrote it, its number and its date. "
    "Amounts and lines are recorded later, with the tool for that kind.",
    kind={"type": "string", "enum": ["invoice", "credit_note", "receipt", "other"],
          "description": "receipt: paid at the till already. other: none of the three"},
    kind_detail=KIND["kind_detail"], supplier=VALUES["supplier"], invoice_number=VALUES["invoice_number"],
    invoice_date=VALUES["invoice_date"])


def misfits(schema: dict, value: object) -> list[str]:
    """Where a value breaks the schema. [] says that the shape is right, and nothing about the values."""
    return [f"{'.'.join(map(str, e.path)) or 'record'} {e.message}" for e in Draft202012Validator(schema).iter_errors(value)]
