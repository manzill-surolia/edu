"""
D4.4 · The check desk: send back the exact error, and only when it can help
Domain 4 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - A useful retry has three things: the document, the failed record and
    the exact error. The same request again has nothing new in it.
  - A retry repairs a wrong format or a misread value. It can't find a
    value that the document doesn't have.
  - Two values that disagree are both kept: stated_total next to
    calculated_total, and conflict_detected sends them to a person.
  - Tool use with a schema ends syntax errors. Semantic errors, such as
    a wrong sum or two dates that can't both be right, need a check.
  - Read in several parts, results need ids: each credit names the id
    of its delivery. Page numbers or similar words don't link them.

KEY IDEAS
  - Two records have the same empty field. Look in the document first:
    if the value is there, ask again. If it isn't, null is right.
  - Distractor: "repeat the request until a record passes". Wrong:
    Claude doesn't hear what to change, and a made-up value can pass.
  - Distractor: "send every wrong date to a person". Wrong: the date is
    in the document, and one retry with the error is enough.
  - Distractor: "keep the later of the two values". Wrong: then nobody
    sees that there was a conflict.
  - Distractor: "a larger model finds the missing value". Wrong: it
    reads the same document.

RUN
  python -m validation.check_desk          scripted, no key needed
  python -m validation.check_desk --live   real Claude: 12-43 requests
"""

from __future__ import annotations

import textwrap
from collections import Counter
from functools import partial

from backend import store
from backend.invoices import INVOICES, text_of
from examples.example_desk import file_record, shown, wrong_fields
from examples.request import NoRecord
from extraction.record_desk import file_document, for_pay_list
from extraction.request import Recorded, tool_request
from extraction.tools import misfits
from validation.checks import NAMED_BY, Found, check, empty, evidence, sums_disagree
from validation.passes import ByPage, by_words, file_by_page, read_by_page, shares
from validation.retry import Checked, checked_record
from validation.tools import PAPER

TODAY = ["HP-4417-pdf", "HP-4417-mail", "BF-61", "NL-0912", "LC-310"]  # a person has read every one of these
BY_PAGE = "BL-2204"


def read_post(client) -> dict[str, Checked]:
    """Today's documents, checked and filed on an empty desk. Returns {document: its record and what the check said}."""
    store.reset()
    read = {}
    for document in TODAY:
        try:
            read[document] = checked_record(client, tool_request(document, [PAPER]), partial(check, text=text_of(document)))
        except NoRecord as why:
            store.hand_over(document, f"no record: {why}")
            continue
        log_findings(document, read[document])
        file_checked(document, read[document])
    return read


def file_checked(document: str, got: Checked) -> None:
    """An invoice that passed goes on the pay list. A conflict, or an error that the retry didn't end, goes to a person."""
    record = got.record
    if record["kind"].casefold() != "invoice":
        file_document(document, Recorded(PAPER["name"], record, got.asked))  # Task 4.3 knows where the other kinds go
    elif in_conflict(record):
        store.hand_over(document, both_values(record))
    elif stops := [f.says for f in got.left if not may_stay_empty(f)]:
        store.hand_over(document, ". Before the retry: ".join(dict.fromkeys([stops[0], got.found[0].says])))
    else:
        file_record(document, for_pay_list(record))


def in_conflict(record: dict) -> bool:
    """Two values for one thing. Values without the flag count too: a schema can't hold one field against another."""
    return bool(record.get("conflict_detected") or record.get("conflicting_values"))  # a page's record has neither field


def may_stay_empty(found: Found) -> bool:
    """The document seemed to name an order number, Claude looked again and found none. That doesn't stop a payment."""
    return found.pattern == "overlooked" and found.field in NAMED_BY


def both_values(record: dict) -> str:
    """Both sides of the conflict, for the person who decides. Code compares the sums itself, whatever Claude lists."""
    values = " or ".join(f"{v['value']} ({v['where']})" for v in record["conflicting_values"])
    return sums_disagree(record) or values or "a conflict without its values"


def log_findings(document: str, got: Checked) -> None:
    # Step 7: Write down what each first answer got wrong. A retry repairs one record and costs a request every time. The
    # count shows which mistake comes back, and that one is worth an example in the prompt (Task 4.2). A conflict that no
    # retry ends is most likely the supplier's mistake, and no prompt can help there.
    left = {f.field for f in got.left}
    for f in got.found:
        store.log_check(document, f.pattern, f.field, repaired=f.field not in left and not in_conflict(got.record))


def outcome(document: str, record: dict | None, made_up: list[str]) -> str:
    """What became of a document, held against what a person read in it."""
    if document in {item["what"] for item in store.HANDOVERS}:
        return "a person"
    if made_up:
        return f"{len(made_up)} made-up values"
    return "wrong" if wrong_fields({document: for_pay_list(record)}) else "right"


def changes(got: Checked) -> str:
    """What the second answer has that the first didn't, field by field."""
    brief = lambda value: str(value).lower() if isinstance(value, bool) else shown(value)
    changed = [f"{field} {brief(got.first[field])} -> {brief(value)}" for field, value in got.record.items()
               if value != got.first[field] and not isinstance(value, list)]
    if got.record["lines"] != got.first["lines"]:
        bare = sum(line["quantity"] is None for line in got.record["lines"])
        changed.append(f"lines {len(got.first['lines'])} -> {len(got.record['lines'])}{f', {bare} without a quantity' if bare else ''}")
    return ", ".join(changed) or "nothing changed"


def gaps_by_field(read: dict[str, Checked]) -> dict[str, tuple[list[str], list[str]]]:
    """{field: (documents that don't have it, documents that do)}, for the fields that were empty in a first answer."""
    table: dict[str, tuple[list[str], list[str]]] = {}
    for document, got in read.items():
        for field in empty(got.first):
            is_there = bool(evidence(field, got.first, text_of(document)))
            table.setdefault(field, ([], []))[is_there].append(document)
    return table


def main() -> None:
    from claude_env import LIVE, get_client
    from demo.check_day import SCRIPT
    from explain import explained
    from validation import old_desk

    say = explained({
        1: "The next try doesn't say what was wrong, and it asks for values that may not be there.",
        2: "Each value has the right shape. Code compares them with each other and with the document.",
        3: "Is the value in the document? Only then is it worth asking again. If not, empty is right.",
        4: "The error goes back as the result of the failed call. So Claude knows what to look at.",
        5: "When a document gives two values, code can't know which is right. So a person sees both.",
        6: "Each page is read alone. Code numbers the deliveries, and a credit names the number.",
        7: "Each finding has a pattern. One that comes back often needs an example in the prompt.",
    })
    client = get_client(SCRIPT)

    print(f"{len(TODAY)} documents came in. Before one is paid, code checks\nits record.\n")
    print('BEFORE, up to three times after any error: "The last\nrecord failed our check. Fill in every value."')
    blind, before = old_desk.read_post(client, TODAY), {}
    say(f"[1] {sum(tries for _, _, tries in blind.values())} requests for {len(TODAY)} documents")
    for document, (record, why, tries) in blind.items():
        invented = [] if why else old_desk.made_up(document, record)
        before[document] = (tries, outcome(document, record, invented))
        print(f"    {document:<13}{tries}x  {why or 'passed'}{', made up: ' + ', '.join(invented) if invented else ''}")
    print("What is wrong: Claude never hears what the error is. And\nmade-up amounts pass the check if they add up.")

    print("\nAFTER, code looks at the error first:")
    read = read_post(client)
    if not read:
        raise SystemExit(f"No document was recorded ({store.HANDOVERS[0]['reason']}).")
    fit = [d for d, got in read.items() if not misfits(PAPER["input_schema"], got.first)]
    failed = {d: got for d, got in read.items() if got.found}
    say(f"[2] {len(fit)} of {len(read)} first answers fit the schema, {len(failed)} fail the check")
    for document, got in failed.items():
        for f in got.found:
            wrapped(f"    {document}: {f.says}")
    say(f"[3] {'empty':<12}{'not there: fine':<18}there: ask again")
    named = lambda documents: ", ".join(documents) if len(documents) < 2 else f"{len(documents)} documents"
    for field, (absent, there) in gaps_by_field(read).items():
        print(f"    {field:<12}{named(absent) or '-':<18}{named(there) or '-'}")
    again = {d: got for d, got in failed.items() if not got.first["conflict_detected"]}
    say(f"[4] asked again, with the error: {len(again)}")
    for document, got in again.items():
        print(f"    {document:<9}{changes(got)}")
    conflicts = {d: got.record["conflicting_values"] for d, got in read.items() if in_conflict(got.record)}
    say(f"[5] the document disagrees with itself: {len(conflicts)}")
    for document, values in conflicts.items():
        for v in values:
            wrapped(f"    {document:<9}{v['value']:<10}{v['where']}")

    whole = post_by_page(client)
    pages = f"{len(whole.deliveries)} deliveries on page 1, {len(whole.credits)} credits on page 2"
    say(f"[6] {BY_PAGE}: {pages if whole.pages else 'not read'}")
    if whole.credits:
        print(f"    {'credit':<16}{'by its words':<14}by its id")
    for credit in whole.credits:
        what, words = credit["what"].split(",")[0][:15], " or ".join(by_words(credit, whole.deliveries))
        shop = whole.deliveries.get(credit["for_delivery"], {}).get("shop", "not known")
        print(f"    {what:<16}{words or '-':<14}{credit['for_delivery'] or 'no id'}, {shop}")
    waits = BY_PAGE in {item["what"] for item in store.HANDOVERS}
    print("    to pay: " + ("a person looks first" if waits else ", ".join(f"{shop} {shown(due)}" for shop, due in shares(whole).items())))

    say(f"[7] found in the first answers: {len(store.CHECKS)}")
    repaired = Counter(c["pattern"] for c in store.CHECKS if c["repaired"])
    for pattern, times in Counter(c["pattern"] for c in store.CHECKS).items():
        print(f"    {pattern:<13}{times}, repaired by the retry: {repaired[pattern]}")

    print(f"\n{'requests':<13}{'BEFORE':<21}AFTER")
    for document, (tries, was) in before.items():
        got = read.get(document)
        now = outcome(document, got and got.record, []) + (", 2 values" if document in conflicts else "")
        print(f"{document:<13}{tries:<3}{was:<18}{got.asked if got else '-':<3}{now}")
    print(f"{'together':<13}{sum(tries for tries, _ in before.values()):<21}{sum(got.asked for got in read.values())}")
    for item in store.HANDOVERS:
        wrapped(f"to a person: {item['what']}, {item['reason']}")
    if not LIVE:
        print("\nScripted replies (demo/check_day.py): they show what the\ncode checks and sends, not how often a retry helps.")


def post_by_page(client) -> ByPage:
    """The invoice with two pages, on the same desk."""
    try:
        whole = read_by_page(client, BY_PAGE)
    except NoRecord as why:
        store.hand_over(BY_PAGE, f"no record: {why}")
        return ByPage({}, [], [])
    for page in whole.pages:
        log_findings(BY_PAGE, page)
    file_by_page(BY_PAGE, whole)
    return whole


def wrapped(words: str) -> None:
    print(textwrap.fill(words, 57, subsequent_indent="      ", break_on_hyphens=False, drop_whitespace=True))


if __name__ == "__main__":
    main()
