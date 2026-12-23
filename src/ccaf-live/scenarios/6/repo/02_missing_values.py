"""
S6.2 · Null, "other" and "unclear": give Claude an honest way to answer
Scenario 6 · Structured Data Extraction

WHAT THE EXAM TESTS
  - A field the document may not have must be nullable. If it can only be a string, Claude has to put something there.
  - An enum needs "other" plus a detail field, so a new kind of document is not forced into the wrong box.
  - "unclear" is for a value that is there but can't be settled. null is for a value that is not there.

EXAM TRAP
  Making every field a required string "so nothing gets missed". That is what makes a model invent a due date.
  (With strict: true every key is listed in "required". The null type is what makes the value optional.)

ALSO KNOW
  Write "type": ["string", "null"]. The word "nullable" comes from OpenAPI, not JSON Schema, and current models
  answer it with a 400 error.

RUN
  python 02_missing_values.py          scripted replies, no key needed
  python 02_missing_values.py --live   real Claude, with the key in your .env file
"""

from __future__ import annotations

from jsonschema import Draft202012Validator

from claude_env import get_client, reply, tool_use
from documents import DOCUMENTS
from extractor import as_document, extract, make_tool

# Step 1: The closed version. Every field must hold a string, and each enum lists only what we thought of.
# A document that has no due date leaves Claude no true answer that fits.
CLOSED = make_tool(
    "record_document", "Record one purchase document.",
    doc_type={"type": "string", "enum": ["invoice", "receipt"]},
    due_date={"type": "string"},
    po_number={"type": "string"},
    currency={"type": "string", "enum": ["GBP", "EUR", "USD"]})

# Step 2: The open version. null = the document doesn't say. "other" + detail = a kind we didn't list.
# "unclear" = the document says something, but not enough to decide.
OPEN = make_tool(
    "record_document", "Record one purchase document. Use null for anything it doesn't state.",
    doc_type={"type": "string", "enum": ["invoice", "receipt", "other"]},
    doc_type_detail={"type": ["string", "null"], "description": "What it is, when doc_type is other. Else null."},
    due_date={"type": ["string", "null"], "description": "Date payment is due, YYYY-MM-DD. null if not stated."},
    po_number={"type": ["string", "null"], "description": "Purchase order number. null if none is printed."},
    currency={"type": "string", "enum": ["GBP", "EUR", "USD", "unclear"],
              "description": "unclear when the document doesn't settle it, such as a bare $ sign."})

# The true answer for the pro forma BS-440, and for the receipt HH-005518 with its bare "$".
TRUE_ANSWERS = {
    "BS-440": {"doc_type": "other", "doc_type_detail": "pro forma invoice", "due_date": None, "po_number": None, "currency": "EUR"},
    "HH-005518": {"doc_type": "receipt", "doc_type_detail": None, "due_date": None, "po_number": None, "currency": "unclear"},
}


def refused_fields(tool: dict, record: dict) -> list[str]:
    """Which fields of a true record does this schema refuse? (Fields it doesn't have are left out.)"""
    schema = tool["input_schema"]
    known = {k: v for k, v in record.items() if k in schema["properties"]}
    return sorted(str(e.path[0]) for e in Draft202012Validator(schema).iter_errors(known))


def next_action(record: dict) -> list[str]:
    # Step 4: Each kind of gap means something different to the code that comes next. An invented value
    # would have looked like a normal one and gone straight through.
    actions = [f"{name}: null, leave it blank" for name in ("due_date", "po_number") if record[name] is None]
    if record["doc_type"] == "other":
        actions.append(f"doc_type: other ({record['doc_type_detail']}), don't pay it")
    if record["currency"] == "unclear":
        actions.append("currency: unclear, ask a person")
    return actions


SCRIPT = [reply("tool_use", tool_use(f"t{i}", "record_document", answer)) for i, answer in enumerate(TRUE_ANSWERS.values(), 1)]

if __name__ == "__main__":
    print("Does the schema accept the TRUE answer?")
    for doc_id, answer in TRUE_ANSWERS.items():
        print(f"[1] closed, {doc_id}: refuses {', '.join(refused_fields(CLOSED, answer)) or 'nothing'}")
        print(f"[2] open,   {doc_id}: refuses {', '.join(refused_fields(OPEN, answer)) or 'nothing'}")

    claude = get_client(SCRIPT)
    for doc_id in TRUE_ANSWERS:
        # Step 3: Extract with the open schema. BS-440 is a good test: "valid until 2026-12-31" is a date, but
        # not a due date, so the right answer is null.
        found = extract(claude, as_document(DOCUMENTS[doc_id]), OPEN)
        print(f"\n[3] {doc_id}")
        for name, value in found.items():
            print(f"      {name:<16} {'null' if value is None else value}")
        for action in next_action(found):
            print(f"[4]   {action}")
