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

#   Good practice: give every field the source may not state a way to say so (null, "other", "unclear"), because a field that must hold a value always gets one.

#   Bad practice: a schema like CLOSED_TOOL, where every field must hold text or a value from a short list: the model has to fill a due date the document never gave.

# Step 1:

# CLOSED_TOOL is a strict tool (strict_tool()) whose fields must hold text or a value from a short list: doc_type only invoice or receipt, currency only GBP, EUR or USD, and no null.
CLOSED_TOOL = strict_tool("record_document", "Record one purchase document.",
                          doc_type={"type": "string", "enum": ["invoice", "receipt"]}, due_date=TEXT, po_number=TEXT,
                          currency={"type": "string", "enum": ["GBP", "EUR", "USD"]})

# SHOWN names the fields this page is about, the ones main() prints for each document.
SHOWN = ("doc_type", "doc_type_detail", "due_date", "po_number", "currency")


def refused_fields(tool: dict, record: dict) -> list[str]:
    """Which fields of a true record does this schema refuse? (Fields it doesn't have are left out.)"""
    schema = tool["input_schema"]
    known = {k: v for k, v in record.items() if k in schema["properties"]}
    return sorted(str(e.path[0]) for e in Draft202012Validator(schema).iter_errors(known))


#   Good practice: give each kind of gap the model reports (null, "other", "unclear") its own next step in code, such as leave it blank or ask a person.

#   Bad practice: treating every record the same once it fits the schema: a currency marked "unclear" goes on to the ledger as if it were known.

# We define next_actions(): it gives the next step for each kind of gap in a record, as a list of texts (-> list[str]).
def next_actions(record: dict) -> list[str]:
    # Step 4:

    # A null due_date is left blank, so the list starts with that line; otherwise it starts empty (if ... else).
    actions = ["due_date: null, leave it blank"] if record["due_date"] is None else []

    # A missing po_number matters only on an invoice (validation/rules.py asks for one there), so only then does a person add it.
    if record["po_number"] is None:
        # On an invoice a person adds it; on anything else we leave it blank (if ... else).
        todo = "a person adds it" if record["doc_type"] == "invoice" else "leave it blank"

        # We append the po_number line with that next step.
        actions.append(f"po_number: null, {todo}")

    # doc_type "other" is a kind nobody listed, such as a pro forma: doc_type_detail says what it is, and it isn't paid.
    if record["doc_type"] == "other":
        actions.append(f"doc_type: other ({record['doc_type_detail']}), don't pay it")

    # A currency that is "unclear" or "other" can't be settled from the record, so a person reads the document.
    if record["currency"] in ("unclear", "other"):
        actions.append(f"currency: {record['currency']}, ask a person")

    # We return the list of next steps.
    return actions


# We define main(): it shows which true answers a closed and an open schema accept, then extracts each document and prints its next steps (-> None).
def main() -> None:
    # We import get_client(), which gives the real client with --live and a scripted one without it.
    from claude_env import get_client

    # We import DOCS, the two documents shown, and SCRIPT, the scripted replies for them.
    from demo.missing_replies import DOCS, SCRIPT

    # We import read_document(), which reads a document from documents/inbox/ by its id.
    from documents.reader import read_document

    # We import label(), which gives the right record a person wrote for a document (evals/labels.json).
    from evals.labels import label

    # We import explained(), which makes a print() that puts each step's note above that step's first line.
    from explain import explained

    # say() prints like print(), and puts each of these notes above the first line that starts with its step number.
    say = explained({
        1: "The closed schema wants text in every field, or a value from a short list. The true answer may not fit.",
        2: "The truth fits now: null = not stated, \"other\" = a type we didn't list, \"unclear\" = a value that can't be settled.",
        3: "BS-440 is an offer, valid until a date. That is not a due date, so the right answer is null. Now the schema allows it.",
        4: "Each kind of gap has its own next step. A made-up value would look like a normal one and go straight through.",
    })

    # We print the question the first part answers.
    print("Does the schema accept the TRUE answer?")

    # We go through both documents.
    for doc_id in DOCS:
        # refused_fields(CLOSED_TOOL, label(doc_id)) lists the fields of the true record the closed schema refuses, or "nothing" (join gives "" for an empty list).
        say(f"[1] closed, {doc_id}: refuses {', '.join(refused_fields(CLOSED_TOOL, label(doc_id))) or 'nothing'}")

        # We do the same with the open RECORD_TOOL, whose fields allow null, "other" and "unclear".
        say(f"[2] open,   {doc_id}: refuses {', '.join(refused_fields(RECORD_TOOL, label(doc_id))) or 'nothing'}")

    # get_client(SCRIPT) gives the real client with --live, or one that plays back SCRIPT.
    client = get_client(SCRIPT)

    # We go through both documents again, now extracting each one.
    for doc_id in DOCS:
        # We print the document's id under an empty line.
        say(f"\n[3] {doc_id}")

        #   Good practice: test your extraction on documents that lack a field, and check that the answer there is null, not a nearby value such as another date.

        #   Bad practice: testing only on complete documents: you never see the model copy an "offer valid until" date into the due date when the schema has no null.

        # Step 3:

        # We try to extract the record; when no usable record comes back, extract() raises NoRecord and the except part runs.
        try:
            # extract(client, content) uses RECORD_TOOL when no tools are given; as_document(text) wraps the document and asks for the call.
            record = extract(client, as_document(read_document(doc_id)))
        except NoRecord as why:
            # NoRecord means the model gave no usable record at all, so we print that a person takes the document, and why.
            say(f"[4]   to a person: {why}")

            # continue goes straight to the next document.
            continue

        # We print each field name of SHOWN, padded to 16 characters (:<16), and its value, with "null" for None (if ... else).
        for name in SHOWN:
            print(f"      {name:<16} {'null' if record[name] is None else record[name]}")

        # next_actions(record) gives the next step for each gap, and we print each one.
        for action in next_actions(record):
            say(f"[4]   {action}")


if __name__ == "__main__":
    main()
