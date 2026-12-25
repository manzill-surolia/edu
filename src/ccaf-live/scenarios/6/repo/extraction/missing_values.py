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

# next_actions(): gives the next step for each kind of gap in one record.
#   def next_actions(...)  makes a function with this name; main() runs it
#                          for each document it extracts
#   record: dict           input: the record, {"due_date": None, ...}
#   -> list[str]           returns one line per gap:
#                          ["due_date: null, leave it blank", ...]
def next_actions(record: dict) -> list[str]:
    # Step 4:

    # If the document gave no due_date (None), the list starts with that line: a null due date is left blank.
    if record["due_date"] is None:
        actions = ["due_date: null, leave it blank"]
    else:
        # If not, there is nothing to say about the due date, so the list starts empty.
        actions = []

    # If the record has no po_number (None), we work out its next step.
    if record["po_number"] is None:
        # If the record is an invoice, a person adds the po_number: validation/rules.py asks for one on an invoice.
        if record["doc_type"] == "invoice":
            todo = "a person adds it"
        else:
            # If not, nobody needs a po_number there, so we leave it blank.
            todo = "leave it blank"

        # We append the po_number line with that next step: "po_number: null, leave it blank".
        actions.append(f"po_number: null, {todo}")

    # doc_type "other" is a kind nobody listed, such as a pro forma: we append a line with doc_type_detail, which says what it is, and it isn't paid.
    if record["doc_type"] == "other":
        actions.append(f"doc_type: other ({record['doc_type_detail']}), don't pay it")

    # A currency that is "unclear" or "other" can't be settled from the record, so we append a line that a person reads the document.
    if record["currency"] in ("unclear", "other"):
        actions.append(f"currency: {record['currency']}, ask a person")

    # We return the list of next steps.
    return actions


# main(): shows which true answers a closed and an open schema accept, then extracts each document and prints its next steps.
#   def main()  makes a function with this name; python -m
#               extraction.missing_values runs it, and so do the tests
#   -> None     returns nothing: it prints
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

    # We go through both documents: "BS-440", then "HH-005518".
    for doc_id in DOCS:
        # We read the true record a person wrote for this document with label(doc_id): a fresh copy each time.
        true_record = label(doc_id)

        # refused_fields() lists the fields of the true record that the closed schema refuses: ["doc_type", "due_date", "po_number"].
        closed_refuses = refused_fields(CLOSED_TOOL, true_record)

        # ", ".join() puts those names into one text with ", " between them; an empty list gives "".
        closed_text = ", ".join(closed_refuses)

        # If the closed schema refused no field (the text is empty), we print "nothing" instead.
        if not closed_text:
            closed_text = "nothing"

        # We print what the closed schema refuses: "[1] closed, BS-440: refuses doc_type, due_date, po_number".
        say(f"[1] closed, {doc_id}: refuses {closed_text}")

        # We read the true record again with label(doc_id), for the open schema.
        true_record = label(doc_id)

        # refused_fields() lists the fields of the true record that the open RECORD_TOOL refuses; its fields allow null, "other" and "unclear".
        open_refuses = refused_fields(RECORD_TOOL, true_record)

        # ", ".join() puts those names into one text; an empty list gives "".
        open_text = ", ".join(open_refuses)

        # If the open schema refused no field (the text is empty), we print "nothing" instead.
        if not open_text:
            open_text = "nothing"

        # We print what the open schema refuses: "[2] open,   BS-440: refuses nothing".
        say(f"[2] open,   {doc_id}: refuses {open_text}")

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
            # We read the document's text from documents/inbox/ with read_document(doc_id).
            text = read_document(doc_id)

            # as_document(text) wraps the text in <document> tags and adds the line that asks for the tool call.
            content = as_document(text)

            # extract(client, content) uses RECORD_TOOL when no tools are given, and gives back the record.
            record = extract(client, content)
        except NoRecord as why:
            # NoRecord means the model gave no usable record at all, so we print that a person takes the document, and why.
            say(f"[4]   to a person: {why}")

            # continue goes straight to the next document.
            continue

        # We go through the field names in SHOWN, the fields this page is about.
        for name in SHOWN:
            # If the field is None, we show the word "null", as the schema calls it.
            if record[name] is None:
                value = "null"
            else:
                # If not, we show the field's value as it is.
                value = record[name]

            # We print the field's name, padded to 16 characters (:<16), and its value: "due_date         null".
            print(f"      {name:<16} {value}")

        # next_actions(record) gives the next step for each gap, and we print each one with say().
        for action in next_actions(record):
            say(f"[4]   {action}")

if __name__ == "__main__":
    main()
