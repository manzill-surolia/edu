"""
S6.2 · The record's fields: null, "other" and "unclear" leave room for the true answer

Each field is described once, here. schemas/tools.py builds the tools from these fields, and evals/labels.json holds
the right answers for them.
"""

from __future__ import annotations

TEXT = {"type": "string"}
# null is written as a type. The word "nullable" comes from OpenAPI, not JSON Schema, and the newest Claude
# models answer it with a 400 error.
TEXT_OR_NULL, NUMBER_OR_NULL = {"type": ["string", "null"]}, {"type": ["number", "null"]}


def obj(**fields: dict) -> dict:
    """An object schema for a strict tool: no extra keys, and every key required, so that a gap is a visible null."""
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


# Step 2: The open schema. null = the document doesn't say. "other" + detail = a kind we didn't list.
# "unclear" = the document says something, but not enough to decide.
FIELDS = {
    "doc_type": {"type": "string", "enum": ["invoice", "receipt", "credit_note", "other"]},
    "doc_type_detail": TEXT_OR_NULL | {"description": "What it is, when doc_type is other. Else null."},
    "vendor": TEXT,
    "document_number": TEXT_OR_NULL | {"description": "Invoice or receipt number. null if none is printed."},
    "issue_date": TEXT_OR_NULL,
    "due_date": TEXT_OR_NULL | {"description": "Date payment is due. null if the document gives none."},
    "po_number": TEXT_OR_NULL | {"description": "Purchase order number. null if none is printed."},
    # A currency nobody listed is "other" too. It needs no detail field: a person takes that record (review/)
    # and reads the currency from the document.
    "currency": {"type": "string", "enum": ["GBP", "EUR", "USD", "other", "unclear"],
                 "description": "other for a currency not listed here. unclear when the document doesn't settle "
                                "it, such as a bare $ sign."},
    "lines": {"type": "array", "items": obj(description=TEXT, quantity=NUMBER_OR_NULL, unit_price=NUMBER_OR_NULL,
                                            amount=NUMBER_OR_NULL)},
    "tax": NUMBER_OR_NULL,
    "total": NUMBER_OR_NULL | {"description": "The final amount to pay, tax included, as printed. null if unreadable."},
}
