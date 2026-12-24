"""
Compare a closed and an open schema on documents with gaps.

Null, "other" and "unclear" leave room for an honest answer.
  - The open fields are in schemas/fields.py.
  - Each kind of gap leads to its own next step.

Run:
  python -m extraction.missing_values          scripted, no key needed
  python -m extraction.missing_values --live   real Claude, your key
"""

from __future__ import annotations

from jsonschema import Draft202012Validator

from extraction.extract import NoRecord, as_document, extract
from schemas.fields import TEXT
from schemas.tools import RECORD_TOOL, strict_tool

# Step 1: Show the closed schema, kept only to compare with.
#   Why: with no due date in a document, Claude has no true answer to give.
#   - Every field must hold a string; each enum lists only what we knew.
#   - So Claude has to put something there, true or not.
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
    # Step 4: Turn each kind of gap into its own next step.
    #   Why: an invented value looks normal and would go straight through.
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
        # Step 3: Extract with the open schema.
        #   Why: now the schema accepts the true answer, even when it is null.
        #   - BS-440 is a good test: "valid until 2026-12-31" is a date,
        #     but not a due date, so the right answer is null.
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
