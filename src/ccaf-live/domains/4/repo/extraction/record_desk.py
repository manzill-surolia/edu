"""
D4.3 · The record desk: a strict shape, with room for the true answer
Domain 4 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - Tool use with a JSON schema is the reliable way to structured
    output: the record is the input of the call, not a text to parse.
  - tool_choice: with "auto" Claude may answer in words, with "any" it
    must call one of the tools, with {"type": "tool", "name": ...} that
    one. Several schemas and an unknown kind of document: "any".
  - A value that a document may not have must be allowed to be null. If
    the schema wants a text there, Claude has to make one up.
  - An enum gets "other" and a field for the detail. So a new kind
    doesn't break anything, and isn't filed under a wrong name.
  - A strict schema stops wrong shapes, not wrong values. Lines that
    don't add up to the total fit it as well.

KEY IDEAS
  - What to use now: the newest Opus, Sonnet and Fable models answer
    "any" and a named tool with a 400 error. Send "auto" with strict
    tools, ask for the call in the message, and check that it came.
  - Distractor: "want a text in every field, then no record has a gap".
    Wrong: the gap is still in the document. Now nobody sees it.
  - Distractor: "always name the invoice tool, most papers are
    invoices". Wrong: then a receipt is recorded as an invoice too.
  - Distractor: "a tighter schema finds wrong totals". Wrong: a schema
    looks at one value at a time. Comparing two is work for code.

RUN
  python -m extraction.record_desk          scripted, no key needed
  python -m extraction.record_desk --live   real Claude: 15-25 requests
"""

from __future__ import annotations

from backend import store
from backend.invoices import FIELDS, INVOICES, NOT_TO_PAY, PRINTED
from examples.example_desk import file_record, shown
from examples.request import NoRecord
from extraction.request import Recorded, record_of
from extraction.tools import RECEIPT, TOOLS, misfits

TODAY = ["HP-4417-pdf", "LC-310", "QC-77", "CH-5521", "HP-ST-03"]  # a person has read every one of these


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
    kind = got.record["kind"].casefold()  # Claude 5.5 and earlier can change the capitals of an enum value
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


def with_sum(record: dict) -> dict:
    # Step 7: "Fits the schema" says that the total is a number. If it is the right one, only a second value can show. So
    # the record holds the total as printed, and code adds up the lines next to it. A deposit has a field of its own.
    amounts = [line["amount"] for line in record["lines"]]
    return record | {"calculated_total": round(sum(amounts), 2) if amounts and None not in amounts else None}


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
    return {d: {f: got.record[f] for f, printed in PRINTED[d].items()
                if printed is None and (got.record.get(f) or "").strip()} for d, got in found.items()}


def ends(found: dict[str, Recorded]) -> dict[str, str]:
    """{document: the sum that will be paid for it, or where else it went}, read from what the desk holds."""
    by_hand = {item["what"] for item in store.HANDOVERS}
    listed = {(r["supplier"], r["invoice_number"]): shown(r["total"]) for r in store.PAY_LIST}
    return {d: "a person" if d in by_hand else "the books" if got.tool == RECEIPT["name"]
            else listed.get((got.record["supplier"], got.record["invoice_number"]), "a copy") for d, got in found.items()}


def to_pay() -> str:
    return shown(sum(record["total"] for record in store.PAY_LIST))


def main() -> None:
    from claude_env import LIVE, get_client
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
    if not LIVE:
        print("\nScripted replies (demo/record_day.py): they show what the\ncode sends, checks and files, not how well Claude reads.")


if __name__ == "__main__":
    main()
