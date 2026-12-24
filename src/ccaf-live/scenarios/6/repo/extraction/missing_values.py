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

# Step 1: Show the old way: a closed schema leaves Claude fabricating values to satisfy required fields.
#
#   Brightwell Signs' pro forma BS-440 has no due date and no purchase order, and it is neither an invoice nor a receipt. A schema where every field must hold a string, and each list holds only the kinds we knew, gives Claude no true answer to put there, so it has to put something, true or not.
#
#   Good practice: give every field the source may not state a way to say so (null, "other", "unclear"), because a field that must hold a value always gets one.
#   Bad practice: a schema like CLOSED_TOOL, where every field must hold text or a value from a short list: Claude has to fill a due date the document never gave.
#
#   There is no fix in this step: it is kept only to compare with, and refused_fields(tool, record) shows which true values it turns away. strict_tool(name, description, **fields) builds it.
# CLOSED_TOOL wants text in due_date and po_number, and allows only invoice or receipt, and only GBP, EUR or USD.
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
    # Step 4: Turn each kind of gap into its own next step, so the system can handle edge cases gracefully.
    #
    #   A gap that is said out loud can be dealt with; an invented value looks like a normal one and goes straight through to the ledger. A null due date on a receipt is fine, but a bare "$" on the Harbour Hardware till slip could be US or Canadian dollars, and only a person can settle it.
    #
    #   Good practice: give each kind of gap Claude reports (null, "other", "unclear") its own next step in code, such as leave it blank or ask a person.
    #   Bad practice: treating every record the same once it fits the schema: a currency marked "unclear" goes on to the ledger as if it were known.
    #
    #   So each kind of answer leads to its own action: leave it blank, a person adds it, don't pay it, or ask a person. next_actions(record) gives that list for one record.
    # A null due_date just stays blank: plenty of documents, such as a paid receipt, have none.
    actions = ["due_date: null, leave it blank"] if record["due_date"] is None else []
    # A missing po_number matters only on an invoice (validation/rules.py asks for one there), so only then does a person add it.
    if record["po_number"] is None:
        todo = "a person adds it" if record["doc_type"] == "invoice" else "leave it blank"
        actions.append(f"po_number: null, {todo}")
    # doc_type "other" is a kind nobody listed, such as a pro forma: doc_type_detail says what it is, and it isn't paid.
    if record["doc_type"] == "other":
        actions.append(f"doc_type: other ({record['doc_type_detail']}), don't pay it")
    # A currency that is "unclear" or "other" can't be settled from the record, so a person reads the document.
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
        # Step 3: Extract with the open schema, where the source documents may not contain the information.
        #
        #   BS-440 is a good test: it says "Offer valid until 2026-12-31", which is a date but not a due date, so the right answer for due_date is null. With the open schema Claude can give that answer instead of copying the wrong date.
        #
        #   Good practice: test your extraction on documents that lack a field, and check that the answer there is null, not a nearby value such as another date.
        #   Bad practice: testing only on complete documents: you never see Claude copy an "offer valid until" date into the due date when the schema has no null.
        #
        #   So Claude now extracts each document with the open RECORD_TOOL, whose fields come from schemas/fields.py: extract(client, content) sends it and returns the record.
        try:
            # extract(client, content) uses RECORD_TOOL when no tools are given; as_document(text) wraps the document and asks for the call.
            record = extract(client, as_document(read_document(doc_id)))
        except NoRecord as why:
            # NoRecord means Claude gave no usable record at all, so a person takes the document.
            say(f"[4]   to a person: {why}")
            continue

        for name in SHOWN:
            print(f"      {name:<16} {'null' if record[name] is None else record[name]}")
        for action in next_actions(record):
            say(f"[4]   {action}")


if __name__ == "__main__":
    main()
