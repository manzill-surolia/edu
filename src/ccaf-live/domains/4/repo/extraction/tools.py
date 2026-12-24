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


# Step 6: Add "other" + detail fields for extensible categorization, so a kind nobody listed still fits.
#
#   An enum of invoice and credit_note has no right answer for a statement of account, so it gets filed under a wrong name, and is paid. With "other" it fits the schema and still says the truth, and the detail says what it calls itself, which kind to add to the list one day.
#
#   Good practice: end every category enum with "other" plus a free-text detail field, so Claude can say a document fits none of your kinds instead of forcing it into one.
#   Bad practice: an enum of only the kinds you thought of: a document that fits none, like a statement of account, gets a wrong kind and can be paid as an invoice.
#
#   So the kind enum ends with "other", and kind_detail holds the name the document gives itself: KIND goes into SUPPLIER_PAPER, and METADATA ends its own enum with "other" too. (An "unclear" value would do the same for a document that leaves its kind open; these documents don't.)
KIND = {
    # "other" is a real value of the enum: called(record) in extraction/record_desk.py sends it to a person with its kind_detail.
    "kind": {"type": "string", "enum": ["invoice", "credit_note", "other"],
             "description": "invoice: asks for money for goods or work. credit_note: gives money back. other: neither of the two"},
    "kind_detail": TEXT_OR_NULL | {"description": "What the document calls itself, when kind is other. Else null"},
}

# Step 4: Design schema fields as optional (nullable) when source documents may not contain the information.
#
#   Not every invoice prints an order number or a tax number. If the field can't be empty, Claude has to invent one; if the key may be skipped, nobody can tell "not there" from "overlooked". Required vs optional fields is the choice, and the answer here is both: the key required, the value nullable.
#
#   Good practice: keep every key required but let a value the document may lack be null, and say in each field's description when null is the right answer.
#   Bad practice: a non-null field for a value many documents lack, like an order number: the only way to satisfy the schema is to make one up.
#
#   So every key stays required by shape(**fields), and each value that a document may lack is TEXT_OR_NULL or NUMBER_OR_NULL, its description saying when it is null: VALUES is the record of SUPPLIER_PAPER.
VALUES = {
    # TEXT_OR_NULL is {"type": ["string", "null"]}: the value may be null, but shape() still makes the key required.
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
