"""
D4.3 · The two strict tools with which Claude records a document

Nothing runs when Claude calls one of them. The schema describes the record that Oakrow wants, and the input of the call is
that record. Every field is required, so a gap is a null that everybody sees and never a missing key. misfits() holds a value
against a schema in our own code: the program uses it to compare, the API does the same work for a strict tool. Only the form
of a date is not looked at here. gap() in examples/example_desk.py does that before an invoice gets on the pay list.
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


# Step 6: The enum names the kinds we know. "other" and its detail are the way out for the next one: the record still
# fits, nothing is filed under a wrong name, and the detail says which kind to add to the list one day.
KIND = {
    "kind": {"type": "string", "enum": ["invoice", "credit_note", "other"],
             "description": "invoice: asks for money for goods or work. credit_note: gives money back. other: neither of the two"},
    "kind_detail": TEXT_OR_NULL | {"description": "What the document calls itself, when kind is other. Else null"},
}

# Step 4: Every value that a document may not have can be null, and its description says when. The key stays required:
# Claude may skip a key that is optional, and then nobody knows if the document has no value or if it was overlooked.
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


def misfits(schema: dict, value: object) -> list[str]:
    """Where a value breaks the schema. [] says that the shape is right, and nothing about the values."""
    return [f"{'.'.join(map(str, e.path)) or 'record'} {e.message}" for e in Draft202012Validator(schema).iter_errors(value)]
