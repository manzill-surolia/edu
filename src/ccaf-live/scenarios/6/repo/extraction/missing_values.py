"""
S6.2 · Null, other and unclear: room for an honest answer
Domain 4 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - A field the document may not have must be optional (nullable). If it
    has to be a string, Claude has to put something there.
  - An enum needs "other" plus a detail field, so a new kind of document
    is not forced into the wrong box.
  - "unclear" is for a value that is there but can't be settled. null is
    for a value that is not there.
  - Sources write dates and amounts in many ways. Put format rules
    (dates as YYYY-MM-DD) in the prompt, next to the strict schema.

KEY IDEAS
  - Here every key is listed in "required", so a gap is a visible null
    and not a missing key. The type is what lets the value be null:
    ["string", "null"].
  - What to use now: a strict schema can also hold a date to YYYY-MM-DD
    with "format": "date". The rule in the prompt still helps, and code
    still checks what a format can't (validation/rules.py).
  - Distractor: "make every field a required string, so nothing gets
    missed". Wrong: that is what makes a model invent a due date.
  - Distractor: "keep the schema and write 'never invent values' in the
    prompt". Wrong: the schema still leaves no true answer that fits.
  - Distractor: "a longer list of document types covers it". Wrong: the
    next new type is still forced into a wrong box. "other" plus a
    detail catches it.

RUN
  python -m extraction.missing_values          scripted, no key needed
  python -m extraction.missing_values --live   real Claude, your key
"""

from __future__ import annotations

from jsonschema import Draft202012Validator

from extraction.extract import NoRecord, as_document, extract
from schemas.fields import TEXT
from schemas.tools import RECORD_TOOL, strict_tool

# Step 1: The closed version, only here to compare with. Every field must hold a string, and each enum lists
# only what we thought of. A document that has no due date leaves Claude no true answer that fits.
CLOSED_TOOL = strict_tool("record_document", "Record one purchase document.",
                          doc_type={"type": "string", "enum": ["invoice", "receipt"]}, due_date=TEXT, po_number=TEXT,
                          currency={"type": "string", "enum": ["GBP", "EUR", "USD"]})

SHOWN = ("doc_type", "doc_type_detail", "due_date", "po_number", "currency")  # the fields this page is about


def refused_fields(tool: dict, record: dict) -> list[str]:
    """Which fields of a true record does this schema refuse? (Fields it doesn't have are left out.)"""
    schema = tool["input_schema"]
    known = {k: v for k, v in record.items() if k in schema["properties"]}
    return sorted(str(e.path[0]) for e in Draft202012Validator(schema).iter_errors(known))


def next_actions(record: dict) -> list[str]:
    # Step 4: Each kind of gap means something different to the code that comes next. An invented value
    # would have looked like a normal one and gone straight through.
    actions = ["due_date: null, leave it blank"] if record["due_date"] is None else []
    if record["po_number"] is None:  # only an invoice needs one (validation/rules.py)
        todo = "a person adds it" if record["doc_type"] == "invoice" else "leave it blank"
        actions.append(f"po_number: null, {todo}")
    if record["doc_type"] == "other":
        actions.append(f"doc_type: other ({record['doc_type_detail']}), don't pay it")
    if record["currency"] in ("unclear", "other"):
        actions.append(f"currency: {record['currency']}, ask a person")
    return actions


def main() -> None:
    from claude_env import get_client
    from demo.missing_replies import DOCS, SCRIPT
    from documents.reader import read_document
    from evals.labels import label
    from explain import explained

    say = explained({
        1: "The closed schema wants text in every field, or a value from a short list. The true answer may not fit.",
        2: "The truth fits now: null = not stated, \"other\" = a type we didn't list, \"unclear\" = a value that can't be settled.",
        3: "BS-440 is an offer, valid until a date. That is not a due date, so the right answer is null. Now the schema allows it.",
        4: "Each kind of gap has its own next step. A made-up value would look like a normal one and go straight through.",
    })

    print("Does the schema accept the TRUE answer?")
    for doc_id in DOCS:
        say(f"[1] closed, {doc_id}: refuses {', '.join(refused_fields(CLOSED_TOOL, label(doc_id))) or 'nothing'}")
        say(f"[2] open,   {doc_id}: refuses {', '.join(refused_fields(RECORD_TOOL, label(doc_id))) or 'nothing'}")

    client = get_client(SCRIPT)
    for doc_id in DOCS:
        say(f"\n[3] {doc_id}")
        # Step 3: Extract with the open schema. BS-440 is a good test: "valid until 2026-12-31" is a date, but
        # not a due date, so the right answer is null.
        try:
            record = extract(client, as_document(read_document(doc_id)))
        except NoRecord as why:
            say(f"[4]   to a person: {why}")
            continue

        for name in SHOWN:
            print(f"      {name:<16} {'null' if record[name] is None else record[name]}")
        for action in next_actions(record):
            say(f"[4]   {action}")


if __name__ == "__main__":
    main()
