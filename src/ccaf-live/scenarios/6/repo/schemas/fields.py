"""
The record's fields, with room for the true answer.

Null, "other" and "unclear" let Claude say what the document says.
  - Each field is described once, here.
  - schemas/tools.py builds the tools from these fields.
  - evals/labels.json holds the right answers for them.
"""

from __future__ import annotations

TEXT = {"type": "string"}
# null is written as a type. "nullable" comes from OpenAPI, not JSON Schema,
# and the newest Claude models answer it with a 400 error.
TEXT_OR_NULL, NUMBER_OR_NULL = {"type": ["string", "null"]}, {"type": ["number", "null"]}


def obj(**fields: dict) -> dict:
    """An object schema for a strict tool: no extra keys, and every key required, so that a gap is a visible null."""
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


# Step 2: Design schema fields as optional (nullable), with enum values like "unclear" for ambiguous cases and "other" + detail.
#
#   Claude needs a true answer for every document, gaps included. A till slip has no due date, a pro forma is neither an invoice nor a receipt, and a bare "$" doesn't say which dollar: null, "other" and "unclear" let Claude say exactly that instead of making something up.
#
#   Good practice: write "may be missing" as a type that allows null, ["string", "null"], and add "other" and "unclear" to lists, so Claude can say what is really there.
#   Bad practice: a list with no "other" or "unclear", such as only GBP, EUR and USD: Claude must force a bare "$" into one of them, and the guess looks certain.
#
#   So a field the document may not state can be null, doc_type has "other" with a doc_type_detail string, and currency has "other" and "unclear": FIELDS holds them, and obj(**fields) still puts every key in required.
FIELDS = {
    # doc_type has "other" for a kind nobody listed, and doc_type_detail (null otherwise) says what it is, such as "pro forma invoice".
    "doc_type": {"type": "string", "enum": ["invoice", "receipt", "credit_note", "other"]},
    "doc_type_detail": TEXT_OR_NULL | {"description": "What it is, when doc_type is other. Else null."},
    "vendor": TEXT,
    # TEXT_OR_NULL lets a field be null when the document doesn't print it; its description tells Claude when that is.
    "document_number": TEXT_OR_NULL | {"description": "Invoice or receipt number. null if none is printed."},
    "issue_date": TEXT_OR_NULL,
    "due_date": TEXT_OR_NULL | {"description": "Date payment is due. null if the document gives none."},
    "po_number": TEXT_OR_NULL | {"description": "Purchase order number. null if none is printed."},
    # A currency nobody listed is "other" too. It needs no detail field:
    # a person takes that record (review/) and reads the document.
    "currency": {"type": "string", "enum": ["GBP", "EUR", "USD", "other", "unclear"],
                 "description": "other for a currency not listed here. unclear when the document doesn't settle "
                                "it, such as a bare $ sign."},
    "lines": {"type": "array", "items": obj(description=TEXT, quantity=NUMBER_OR_NULL, unit_price=NUMBER_OR_NULL,
                                            amount=NUMBER_OR_NULL)},
    "tax": NUMBER_OR_NULL,
    "total": NUMBER_OR_NULL | {"description": "The final amount to pay, tax included, as printed. null if unreadable."},
}
