"""
The record desk: a strict shape, with room for the true answer.

Records supplier documents with a strict tool, before and after.
  - Before: JSON on request, then a closed schema (old_desk.py).
  - After: nulls, an "other" kind, and a total checked in code.
  - Then: extract_metadata first, forced, and the rest after it.

Run:
  python -m extraction.record_desk          scripted, no key needed
  python -m extraction.record_desk --live   real Claude: 24-38 requests
"""

from __future__ import annotations

from backend import store
from backend.invoices import FIELDS, INVOICES, NOT_TO_PAY, PRINTED
from examples.example_desk import file_record, shown
from examples.request import NoRecord
from extraction.request import FIRST_MODEL, Recorded, choice_for, metadata_of, record_of
from extraction.tools import METADATA, RECEIPT, SUPPLIER_PAPER, TOOLS, misfits

TODAY = ["HP-4417-pdf", "LC-310", "QC-77", "CH-5521", "HP-ST-03"]  # a person has read every one of these

# A name for the type below.
# One document in two requests: (its head, the rest as recorded), or (its head, None) when a person reads the rest.
HeadAndRest = tuple[dict, Recorded | None]


def read_post(client, tools: list[dict], file) -> dict[str, Recorded]:
    """Today's documents, recorded with these tools and filed on an empty desk. Returns {document: what Claude recorded}."""
    store.reset()
    found = {}
    for document in TODAY:
        try:
            found[document] = record_of(client, document, tools)
            file(document, found[document])
        except NoRecord as why:
            store.hand_over(document, f"no record: {why}")
    return found


def file_document(document: str, got: Recorded) -> None:
    """The tool and the kind decide where a record goes. Only an invoice whose values agree gets to the pay list."""
    if got.tool == RECEIPT["name"]:
        if gaps := [field for field in ("merchant", "receipt_date", "total") if got.record[field] is None]:
            store.hand_over(document, f"a receipt, no {', '.join(gaps)}")
        else:
            store.book(got.record)
        return
    kind = got.record["kind"].casefold()  # a model of version 5.5 or earlier can change the capitals of an enum value
    if kind != "invoice":
        store.hand_over(document, called(got.record) if kind == "other" else "a credit note")
        return
    record = with_sum(got.record)
    if why := disagrees(record):
        store.hand_over(document, why)
    else:
        file_record(document, for_pay_list(record))


def called(record: dict) -> str:
    """What the document is when no kind of the enum fits it."""
    return f'"{(record["kind_detail"] or "").strip() or "a kind without a name"}"'


#   Good practice: have the model copy printed values as they are and check in code that they agree, because a schema checks each value's type, never that values fit together.

#   Bad practice: trusting a record because it passed the strict schema: a total that isn't the sum of its lines is still a valid number, and it gets paid.

# with_sum(): adds the sum of a record's lines to it, worked out in code.
#   def with_sum(...)  makes a function with this name
#   record: dict       input: one record, as the model wrote it
#   -> dict            returns a new dict: the record with one key more,
#                      calculated_total
def with_sum(record: dict) -> dict:
    # Step 7:

    # A short for loop in brackets: the amount of every line, as a list.
    #   record["lines"]  the lines of the record, a list of dicts
    #   for line in ...  goes through the lines
    #   line["amount"]   reads one line's amount: 192.0, or None
    #   [...]            the new list: [192.0, 188.0, 32.0]
    amounts = [line["amount"] for line in record["lines"]]

    # If there are lines (amounts is not empty) and no amount is missing (None not in amounts), we add them up and round to cents.
    #   sum(amounts)   adds the amounts up: 412.0
    #   round(..., 2)  rounds the sum to cents
    if amounts and None not in amounts:
        calculated_total = round(sum(amounts), 2)
    else:
        # Otherwise (no lines, or a line without an amount) we set calculated_total to None, so a total is never checked against half of its lines.
        calculated_total = None

    # We return the record with calculated_total added.
    #   record | {...}  a new dict with the keys of both
    return record | {"calculated_total": calculated_total}


def disagrees(record: dict) -> str:
    """Why these values can't all be right, or "". Neither of the two totals is overwritten: a person needs to see both."""
    stated, added_up, paid = record["stated_total"], record["calculated_total"], record["already_paid"] or 0
    if stated is None:
        return ""  # a gap: file_record() finds it and says which value is missing
    if added_up is None:
        return "no amounts to hold the total against"
    if round(stated, 2) != added_up:
        return f"total {shown(stated)}, lines {shown(added_up)}"
    return "" if 0 <= paid < stated else f"paid {shown(paid)} of {shown(stated)}: is anything left?"


def for_pay_list(record: dict) -> dict:
    """The four fields of the pay list. Its total is what is still to pay."""
    stated = record["stated_total"]
    return {field: record.get(field) for field in FIELDS} | {
        "total": None if stated is None else round(stated - (record["already_paid"] or 0), 2)}


def made_up(found: dict[str, Recorded]) -> dict[str, dict]:
    """{document: values that Claude wrote although the document has none}, as the person who read it says."""
    invented = {}
    for d, got in found.items():
        # PRINTED[d] holds None for each field the document doesn't have; a value the model wrote there was made up.
        values = {}
        for f, printed in PRINTED[d].items():
            if printed is None and (got.record.get(f) or "").strip():
                values[f] = got.record[f]
        invented[d] = values
    return invented


def ends(found: dict[str, Recorded]) -> dict[str, str]:
    """{document: the sum that will be paid for it, or where else it went}, read from what the desk holds."""
    by_hand = {item["what"] for item in store.HANDOVERS}
    listed = {(r["supplier"], r["invoice_number"]): shown(r["total"]) for r in store.PAY_LIST}
    return {d: "a person" if d in by_hand else "the books" if got.tool == RECEIPT["name"]
            else listed.get((got.record["supplier"], got.record["invoice_number"]), "a copy") for d, got in found.items()}


def then_tool(head: dict) -> str:
    """Enrichment starts from the head of a document: the one tool for the rest of it, or "" when a person takes it."""
    kind = head["kind"].casefold()
    return RECEIPT["name"] if kind == "receipt" else "" if kind == "other" else SUPPLIER_PAPER["name"]


def head_then_rest(client, document: str) -> HeadAndRest:
    """The head first, then the rest with only the tool its kind names. No tool: None, a person reads it."""
    head = metadata_of(client, document)
    tool = then_tool(head)
    return head, record_of(client, document, [t for t in TOOLS if t["name"] == tool]) if tool else None


def in_brief(got: Recorded) -> str:
    """The tool of the second request and the total it recorded."""
    total = got.record.get("stated_total", got.record.get("total"))
    return f"{got.tool}, total {shown(total)}{', asked twice' if got.asked > 1 else ''}"


def in_short(choice: dict) -> str:
    """{"type": "tool", "name": "extract_metadata", ...} as "tool extract_metadata"."""
    return " ".join(filter(None, (choice["type"], choice.get("name"))))


def to_pay() -> str:
    return shown(sum(record["total"] for record in store.PAY_LIST))


def main() -> None:
    from claude_env import LIVE, MODEL, get_client
    from demo.record_day import SCRIPT
    from explain import explained
    from extraction.old_desk import CLOSED_TOOL, file_closed, read_by_words

    say = explained({
        1: "Nothing holds Claude to the form. A sentence or a lost comma stops the program.",
        2: "The input of a tool call is the record. strict: true holds it to the schema.",
        3: "The schema wants a text in every field and knows two kinds. The truth may not fit.",
        4: "Now a value may be null. A gap is seen as a gap, and nobody has to fill it in.",
        5: "The kind is unknown, so Claude picks the tool. Words instead of a call: ask once more.",
        6: '"other" plus a detail: a new kind fits, and is not filed under a wrong name.',
        7: "The schema looks at one value at a time. Code compares the total with the lines.",
        8: "The head is read first, forced where the model allows it. Its kind picks the one tool sent for the rest.",
    })
    client = get_client(SCRIPT)
    right = {d: INVOICES[d]["right"]["total"] for d in TODAY if d in INVOICES}

    print(f"{len(TODAY)} documents came in: {len(right)} invoices, a receipt and a\nstatement of account. To pay: {shown(sum(right.values()))}.\n")
    print('BEFORE, only words: "Answer only with JSON."')
    replies = {d: read_by_words(client, d) for d in TODAY}
    say(f"[1] {sum(not why for _, why in replies.values())} of {len(TODAY)} replies can be used")
    for document, (_, why) in replies.items():
        if why:
            print(f"    {document}: {why}")

    print("\nBEFORE, a strict tool with text in every field:")
    closed = read_post(client, [CLOSED_TOOL], file_closed)
    if not closed:
        raise SystemExit(f"No document was recorded ({store.HANDOVERS[0]['reason']}). Nothing to compare.")
    fit = [d for d, got in closed.items() if not misfits(CLOSED_TOOL["input_schema"], got.record)]
    say(f"[2] {len(fit)} of {len(TODAY)} records fit the schema")
    invented, before, was = made_up(closed), ends(closed), to_pay()
    say(f"[3] filled in, though the document has no such value: {sum(map(len, invented.values()))}")
    for document, values in invented.items():
        if values:
            print(f"    {document:<13}{', '.join(f'{field} {value}' for field, value in values.items())}")
    print(f"    as an invoice: {', '.join(f'the {NOT_TO_PAY[d]}' for d in NOT_TO_PAY if '$' in before.get(d, '')) or 'nothing else'}")
    print(f"    on the pay list: {was}, not {shown(sum(right.values()))}")
    print("What is wrong: each record has the right shape. But the\nschema has no room for \"not there\" and \"something else\".")

    print("\nAFTER, two tools with room for both:")
    found = read_post(client, TOOLS, file_document)
    say(f"[4] filled in, though the document has no such value: {sum(map(len, made_up(found).values()))}")
    papers = {d: got.record for d, got in found.items() if got.tool != RECEIPT["name"]}
    for document, record in papers.items():
        print(f"    {document:<13}{', '.join(f'{field} {shown(record[field])}' for field in PRINTED[document])}")
    say("[5] the tool that Claude picked:")
    for document, got in found.items():
        print(f"    {document:<13}{got.tool}{', asked twice' if got.asked > 1 else ''}")
    others = [d for d, record in papers.items() if record["kind"].casefold() == "other"]
    say(f"[6] neither an invoice nor a credit note: {len(others)}")
    for document in others:
        print(f"    {document:<13}other, {called(papers[document])}")
    say(f"[7] {'invoice':<13}{'total':<12}{'lines':<12}deposit")
    for document, record in papers.items():
        if record["kind"].casefold() == "invoice":
            sums = [shown(with_sum(record)[field]) for field in ("stated_total", "calculated_total", "already_paid")]
            print(f"    {document:<13}{sums[0]:<12}{sums[1]:<12}{sums[2]}")

    after = ends(found)
    print(f"\nWhat is paid:    {'BEFORE':<12}{'AFTER':<12}right")
    for document in TODAY:
        due = shown(right[document]) if document in right else "nothing"
        print(f"    {document:<13}{before.get(document, 'a person'):<12}{after.get(document, 'a person'):<12}{due}")
    for item in store.HANDOVERS:
        print(f"to a person: {item['what']}, {item['reason']}")

    print("\nTHEN, the head first, and only then the rest:")
    say(f"[8] tool_choice for {METADATA['name']} alone:")
    for model in dict.fromkeys((FIRST_MODEL, MODEL)):
        choice = choice_for(model, [METADATA])
        print(f"    {model:<18}{in_short(choice)}{', it refuses tool and any' if choice['type'] == 'auto' else ''}")
    print(f"    {'two tools:':<18}{in_short(choice_for(FIRST_MODEL, TOOLS))}, on {FIRST_MODEL}")
    for document in TODAY:
        try:
            head, got = head_then_rest(client, document)
        except NoRecord as why:
            print(f"    {document:<13}no record: {why}")
            continue
        print(f"    {document:<13}{head['kind']:<12}-> {in_brief(got) if got else 'a person'}")
    if not LIVE:
        print("\nScripted replies (demo/record_day.py): they show what the\ncode sends, checks and files, not how well Claude reads.")


if __name__ == "__main__":
    main()
