"""
D4.2 · The example desk: show a few hard choices, and say why
Domain 4 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - The instruction is clear and the results are still uneven: add 2-4
    worked examples, picked for the cases that go wrong.
  - Each example gives the reason for its answer, also against the
    likely other one. Claude can use a reason in a case it hasn't seen.
  - Documents in several layouts: one example per hard layout. It helps
    when a field comes back null although the document has it.
  - In a review, show code that is fine next to a real problem. That
    lowers the false positives and keeps the real findings.
  - A request fits two tools: show which one comes first, and why the
    other doesn't fit.

KEY IDEAS
  - An example also fixes the form of the answer: show the record or
    the finding exactly as you want to get it.
  - Distractor: "use a larger model for the bad scans". Wrong: nobody
    has told it either which of four dates is meant.
  - Distractor: "ask again when the date is null". Wrong as the first
    repair: the words are as vague as before, and a wrong date isn't
    null.
  - Distractor: "one prompt per layout". Wrong: the choice is open
    inside every layout, and now there are three prompts to keep.
  - Distractor: "force a tool call". Wrong: that makes sure that a tool
    is called, not that it is the right one.

RUN
  python -m examples.example_desk          scripted replies, no key needed
  python -m examples.example_desk --live   real Claude: 20 short answers
"""

from __future__ import annotations

from datetime import date

from backend import store
from backend.decisions import DECISIONS
from backend.invoices import FIELDS, INVOICES, text_of
from backend.questions import QUESTIONS
from criteria.request import REPORT, NotReviewed, findings_schema, for_claude, parts, read_findings, review_request
from criteria.score import decision_for
from examples import prompt
from examples.request import INVOICE_TASK, QUESTION_TASK, NoRecord, first_tool, read_record, record_request

TODAY = ["HP-4417-pdf", "HP-4417-scan", "HP-4417-mail", "NL-0912", "QC-77"]  # a person has read every one of these
CHANGE = "PR-67"
SHORT = {"invoice_number": "number", "invoice_date": "date"}  # as the run prints them


def read_post(client, system: str) -> dict[str, dict]:
    """Today's documents, read with this prompt and filed on an empty desk. Returns {document: its record}."""
    store.reset()
    records = {}
    for document in TODAY:
        try:
            records[document] = read_record(client.messages.create(**record_request(document, system)))
            file_record(document, records[document])
        except NoRecord as why:
            store.hand_over(document, f"no record: {why}")
    return records


def file_record(document: str, record: dict) -> None:
    # Step 2: Only a complete record goes on the pay list, and one invoice goes on it once. So a null costs a
    # person's time. A wrong date in a complete record costs more: here nothing looks wrong, and nobody checks it.
    if reason := gap(record):
        store.hand_over(document, reason)
    elif store.put_on_list(record) == "differs":
        store.hand_over(document, "differs from the list")


def gap(record: dict) -> str:
    """Why this record can't go on the pay list, or ""."""
    if empty := [SHORT.get(f, f) for f in FIELDS if store.as_compared(record[f]) in (None, "")]:
        return f"no {', '.join(empty)}"
    try:
        written = date.fromisoformat(record["invoice_date"]).isoformat()
    except ValueError:
        written = None
    return "" if written == record["invoice_date"] else f"{record['invoice_date']} is no date in the form YYYY-MM-DD"


def wrong_fields(records: dict[str, dict]) -> list[tuple[str, str]]:
    # Step 1: Measure first, on documents that a person has read too. Count field by field: "the date, in the
    # scan and in the mail" says what an example has to show. One figure for the whole prompt doesn't.
    return [(document, field) for document, record in records.items() for field in FIELDS
            if store.as_compared(record[field]) != store.as_compared(INVOICES[document]["right"][field])]


def compare(before: dict[str, dict], after: dict[str, dict]) -> list[tuple[str, str, list[str], list[str]]]:
    """[(document, its layout, wrong fields before, wrong fields after)]"""
    # Step 5: Send the same documents with the same words and the same schema. Only the examples are new. Claude's
    # answers also vary a little from run to run, so a real comparison needs more documents than these five. A
    # document that one of the two runs didn't read is left out of both counts.
    old, new = wrong_fields(before), wrong_fields(after)
    return [(d, INVOICES[d]["layout"], [f for x, f in old if x == d], [f for x, f in new if x == d]) for d in TODAY if d in before and d in after]


def review_change(client, system: str) -> list[dict] | None:
    """PR-67 by the rules of Task 4.1, with or without examples behind them. None: not reviewed, a person takes it."""
    names = list(parts(for_claude())[REPORT])
    try:
        findings = read_findings(client.messages.create(**review_request(CHANGE, system, findings_schema(names))))
    except NotReviewed as why:
        store.hand_over(CHANGE, f"not reviewed: {why}")
        return None
    store.post(CHANGE, findings)
    return findings


def shown(value: object) -> str:
    return "null" if value is None else f"${value:,.2f}" if isinstance(value, float | int) else str(value)


def in_words(records: dict[str, dict], document: str, field: str) -> str:
    right = INVOICES[document]["right"][field]
    return f"{document:<14}{SHORT.get(field, field):<7}{shown(records[document][field])}, not {shown(right)}"


def on_the_desk() -> str:
    """What the pay list holds, and what a person has to do."""
    listed = ", ".join(r["invoice_number"] for r in store.PAY_LIST) or "nothing"
    return "\n      ".join([f"on the pay list: {listed}", *(f"to a person: {h['what']}, {h['reason']}" for h in store.HANDOVERS)])


def main() -> None:
    from backend.changes import lines_of
    from claude_env import LIVE, get_client
    from demo.example_day import SCRIPT
    from explain import explained

    say = explained({
        1: "A person read the same documents, so each field can be held against the right value.",
        2: "A gap goes to a person. A wrong value looks complete, so it can reach the pay list.",
        3: "Each example settles a choice that the words leave open, with the reason for it.",
        4: "The words stay the same. A line of today's documents would give the answer away.",
        5: "Only the examples are new. A layout without one shows if the reasons carry over.",
        6: "A function may pass its error on if a caller tells a person. The examples show both.",
        7: "Some questions fit two tools. The examples say why one comes first, and not the other.",
    })
    client = get_client(SCRIPT)

    print(f"{len(TODAY)} documents came in for Oakrow's pay list. One invoice,\nHP-4417, came as a PDF, as a scan and in a mail.\n")
    print('BEFORE, only words:\n    "The dates come in many formats: give each one as\n     YYYY-MM-DD."')
    before = read_post(client, INVOICE_TASK)
    if not before:
        raise SystemExit(f"No document was read ({store.HANDOVERS[0]['reason']}). Nothing to compare.")
    wrong, by_hand = wrong_fields(before), [h["what"] for h in store.HANDOVERS]
    say(f"[1] wrong: {len(wrong)} of {len(before) * len(FIELDS)} fields")
    for document, field in wrong:
        print(f"      {in_words(before, document, field)}")
    say(f"[2] {on_the_desk()}")
    print(f"      wrong on the list, and nobody notices: {len([d for d, _ in wrong if d not in by_hand])} fields")
    print("What is missing: the words give the form of a date. They\ndon't say which date is meant, or how to read a hard one.")

    print("\nAFTER, the same words and a few worked examples:")
    system = prompt.with_examples(INVOICE_TASK, prompt.INVOICES)
    examples = prompt.read_examples(system)
    say("[3] examples/invoices.md shows:")
    for e in examples:
        print(f"      {e.layout:<6}{e.shows}")
    same = prompt.borrowed(examples, [text_of(d) for d in TODAY])
    say(f"[4] {len(examples)} examples, {len(same)} lines of them from today's documents")
    after = read_post(client, system)
    pairs, taught = compare(before, after), {e.layout for e in examples}
    say(f"[5] {'wrong fields':<20}{'BEFORE':<9}{'AFTER':<8}an example?")
    for document, layout, old, new in pairs:
        print(f"      {document:<18}{len(old):<9}{len(new):<8}{'yes' if layout in taught else 'no'}")
    if pairs and sum(len(p[2]) for p in pairs) <= sum(len(p[3]) for p in pairs):  # it can happen with --live
        print("      no field got better: leave the examples out, or\n      compare on harder documents")
    print(f"      {on_the_desk()}")
    for document, field in wrong_fields(after):
        print(f"      still wrong: {' '.join(in_words(after, document, field).split())}")
        print(f"        show next: {INVOICES[document]['hard']}")

    rules = for_claude()
    first, second = review_change(client, rules), review_change(client, prompt.with_examples(rules, prompt.REVIEWS))
    say(f"[6] {CHANGE}, by the review rules of Task 4.1:")
    if first is None or second is None:
        print("      not reviewed twice, so nothing to compare")
    else:
        code = {number: text for _, number, _, text in lines_of(CHANGE)}
        said = lambda findings, d: "reported" if any(decision_for(CHANGE, f) is d for f in findings) else "left out"
        print(f"      {'':<15}{'the team':<11}{'BEFORE':<11}AFTER")
        for d in DECISIONS[CHANGE]:
            name = next(code[n] for n in range(d["lines"][0], 0, -1) if code[n].startswith("def ")).split("(")[0][4:]
            print(f"      {name:<15}{'a problem' if d['problem'] else 'fine':<11}{said(first, d):<11}{said(second, d)}")
        for f in second:
            if decision_for(CHANGE, f) is None:  # only with --live: a person has to look at it
                print(f"      not decided yet: line {f['line']} {f['problem'][:60]}")

    system = prompt.with_examples(QUESTION_TASK, prompt.QUESTIONS)
    chosen = {q: (first_tool(client, q, QUESTION_TASK), first_tool(client, q, system)) for q in QUESTIONS}
    hits = [sum(tools[i] == QUESTIONS[q] for q, tools in chosen.items()) for i in (0, 1)]
    say(f"[7] the right tool first: BEFORE {hits[0]}, AFTER {hits[1]} of {len(QUESTIONS)}")
    for question, (old, new) in chosen.items():
        if (old, new) != (QUESTIONS[question],) * 2:
            print(f"      {question}\n        {old} -> {new}")
    if not LIVE:
        print("\nScripted replies (demo/example_day.py): they show what the\ncode sends and counts, not how much examples help Claude.")


if __name__ == "__main__":
    main()
