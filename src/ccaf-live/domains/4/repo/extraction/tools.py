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


#   Good practice: end every category enum with "other" plus a free-text detail field, so the model can say a document fits none of your kinds instead of forcing it into one.

#   Bad practice: an enum of only the kinds you thought of: a document that fits none, like a statement of account, gets a wrong kind and can be paid as an invoice.

# Step 6:

# KIND: the two fields that say what kind of document was recorded.
#   "kind": {...}           the first field: a text, one value of the enum
#   "enum": [..., "other"]  the allowed values; the last one is for a
#                           document that is neither of the two before it
#   "other"                 a real value: file_document() hands such a
#                           document to a person; called(record) names it
#   "description": "..."    tells the model when each value fits
#   "kind_detail": ...      the second field: what the document calls
#                           itself, "statement of account", or null
#   TEXT_OR_NULL | {...}    a text or null, with a description added
KIND = {
    "kind": {"type": "string", "enum": ["invoice", "credit_note", "other"],
             "description": "invoice: asks for money for goods or work. credit_note: gives money back. other: neither of the two"},
    "kind_detail": TEXT_OR_NULL | {"description": "What the document calls itself, when kind is other. Else null"},
}

#   Good practice: keep every key required but let a value the document may lack be null, and say in each field's description when null is the right answer.

#   Bad practice: a non-null field for a value many documents lack, like an order number: the only way to satisfy the schema is to make one up.

# Step 4:

# VALUES: the fields of a record: a value may be null, a key never missing.
#   "supplier": ...            one field: its name, then its schema
#   TEXT_OR_NULL               {"type": ["string", "null"]}: a text, or
#                              null when the document has no such value
#   | {"description": "..."}   a new dict: the type and a description
#   DATE_OR_NULL               a date as YYYY-MM-DD, or null
#   "null if none is printed"  tells the model when null is the answer
#   "lines": {...}             a list ("array"), with one item for each row
#   "items": shape(...)        what a row is: an object with four fields
#   NUMBER_OR_NULL             a number, or null: a row can lack a price
#   "stated_total"             the total as printed, also when it is wrong
#   "already_paid"             a deposit, or null when none is named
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

# SUPPLIER_PAPER: the strict tool for what a supplier wrote about money.
#   strict_tool(...)          builds the tool, a dict; shape() inside it
#                             makes every key required
#   "record_supplier_paper"   the tool's name
#   "Records what ..." "..."  its description; two texts side by side
#                             are one text
#   **KIND                    passes each key of KIND as a named argument:
#                             kind=..., kind_detail=...
#   **VALUES                  the same for VALUES: supplier=..., lines=...
SUPPLIER_PAPER = strict_tool(
    "record_supplier_paper", "Records what a supplier wrote about money that is owed: an invoice, a credit note, or another "
    "paper such as a reminder. Not for a purchase that was paid at the till.", **KIND, **VALUES)

# RECEIPT: the strict tool for a till or card receipt, with fields of its own.
#   strict_tool(...)            builds the tool, as above
#   "record_receipt"            the tool's name
#   "Records a till ..." "..."  its description: for what is paid already,
#                               not for a paper that asks for money
#   merchant=TEXT_OR_NULL       a field: who sold it, or null
#   receipt_number=...          a field: the receipt's number, or null
#   receipt_date=DATE_OR_NULL   a field: a date as YYYY-MM-DD, or null
#   total=NUMBER_OR_NULL        a field: a number, or null
#   paid_with=... | {...}       a text or null, with a description: cash,
#                               or the kind of card
RECEIPT = strict_tool(
    "record_receipt", "Records a till or card receipt: the shop has paid already and has the goods. Not for a paper that asks "
    "for money.",
    merchant=TEXT_OR_NULL, receipt_number=TEXT_OR_NULL, receipt_date=DATE_OR_NULL, total=NUMBER_OR_NULL,
    paid_with=TEXT_OR_NULL | {"description": "As printed: cash, or the kind of card. null if it isn't there"})

# TOOLS lists both tools; read_post() in record_desk.py offers them together, so the model picks the one that fits the document.
TOOLS = [SUPPLIER_PAPER, RECEIPT]

# METADATA: the strict tool for the head of a document, read before the rest.
#   strict_tool(...)           builds the tool, as above
#   "extract_metadata"         the tool's name
#   "Records only ..." "..."   its description: amounts and lines come later
#   kind={..., "enum": [...]}  a kind of its own: "receipt" is among its
#                              values too, and "other" ends them
#   kind_detail=KIND[...]      the same field as in KIND
#   supplier=VALUES[...]       the same field as in VALUES
#   invoice_number=...         also from VALUES, and so is invoice_date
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
