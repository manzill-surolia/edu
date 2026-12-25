"""
The batch desk: half the price for work that can wait a day.

Sends today's work now or in a batch, and repairs what failed.
  - The blocking review goes now; documents go in a batch.
  - Results are matched by custom_id; each failure gets its repair.
  - A new prompt is tried on a few documents before its batch.

Run:
  python -m batches.batch_desk          scripted, no key needed
  python -m batches.batch_desk --live   real Claude: 1 review now,
                                        a real batch of 8 documents,
                                        and 3 calls for a new prompt
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import partial

from backend import store
from backend.invoices import text_of
from backend.workloads import MONTH
from batches.failures import Answer, instead, read_result
from batches.pages import document_request, join
from batches.plan import BATCH, NOW, cost, every, for_repairs, hours, in_words, slack, way
from batches.sample import DAY_FIRST, SAMPLE, TOMORROW, full_batch, passed, try_on_sample
from batches.send import check_names, review_now, send
from examples.example_desk import shown
from validation.check_desk import file_checked, log_findings, outcome, wrapped
from validation.checks import check
from validation.retry import Checked

CHANGE = "PR-61"  # its developer can't merge before the review is there
TODAY = ["HP-4417-pdf", "HP-4417-mail", "BF-61", "QC-77", "NL-0912", "PF-9060", "LC-310", "HP-ST-03"]
PROMISE = next(work.needed_in for work in MONTH if work.name == "invoice")  # 30 hours after an invoice came in
MAX_ROUNDS = 3  # the first batch, and two more for what failed

# Names for the types below, from the inside out.
# The custom_ids of a document's requests: ["BF-61"], or one for each page.
CustomIds = list[str]

# Each document -> the custom_ids of its requests: {"BF-61": ["BF-61"]}
IdsByDocument = dict[str, CustomIds]


@dataclass
class Night:
    """What one round after the other has brought."""
    made_of: IdsByDocument  # document -> the custom_ids of its requests: its own name, or one for each page
    first: dict[str, Answer] = field(default_factory=dict)  # custom_id -> the first answer with a record
    records: dict[str, dict] = field(default_factory=dict)  # custom_id -> its last record
    person: dict[str, str] = field(default_factory=dict)  # document -> why no other try can help
    asked: Counter = field(default_factory=Counter)  # document -> how many requests it took
    paid: Counter = field(default_factory=Counter)  # way -> how many answers came that way. The others are not billed
    read: dict[str, Checked] = field(default_factory=dict)  # document -> its record at the end, and what the check said

    def document(self, custom_id: str) -> str:
        """Whose request this is. Looked up, never cut out of the id."""
        return next(document for document, ids in self.made_of.items() if custom_id in ids)


# run_night(): carries every document to its end: a record on the pay list, or a person who has it.
#   def run_night(...)     makes a function with this name
#   client                 the connection to the model
#   documents: list[str]   input: the documents' names, ["BF-61", ...]
#   needed_in: timedelta   input: the time left from now, 26 hours
#   sleep                  input: a function that waits some seconds
#   log=lambda line: None  where the log goes; nowhere when left out
#   -> Night               returns the Night: all that the rounds brought
def run_night(client, documents: list[str], needed_in: timedelta, sleep, log=lambda line: None) -> Night:
    # check_names(documents) makes sure every name can be a custom_id; if one can't, it raises ValueError before anything is sent.
    check_names(documents)

    # We start a Night for these documents: its made_of leads from each name to a list with that name (the braces are a short for loop that makes a dict).
    #   {document: [document] ...}  what the dict gets for each document:
    #                               its name -> a list with that name
    #   for document in documents   goes through the documents' names
    #   Night({...})                a new Night; the dict is its made_of,
    #                               {"BF-61": ["BF-61"], ...}
    night = Night({document: [document] for document in documents})

    # We keep the time left in left: 26 hours at the start, and each round takes its time off.
    left = needed_in

    # We build one request for each document, under the document's name.
    #   {document: ... for ...}     a short for loop that makes a dict
    #   for document in ...         goes through the names in night.made_of
    #   document_request(document)  the request that asks for its record
    waiting = {document: document_request(document) for document in night.made_of}

    # We go round at most MAX_ROUNDS (3) times, counting the rounds in `tries` from 1.
    for tries in range(1, MAX_ROUNDS + 1):
        #   Good practice: keep every batch answer that came back and resend only what failed, by batch or normal calls depending on the time left before the deadline.

        #   Bad practice: resubmitting the whole batch: you pay twice for answers you already have, and the new batch may take another 24 hours.

        # Step 6:

        # way() picks the way for this round from the time left: "batch" when 25 hours or more are left for a batch and its repairs, else "now".
        go = way(left)

        # If this is the first round (tries == 1), its log lines start with "[4]": the first send.
        if tries == 1:
            begin = "[4]"
        else:
            # If not, they start with "[6]" and the time left in hours (hours(left) in an f-string): "[6] 25.4 hours left:", the repair rounds.
            begin = f"[6] {hours(left)} hours left:"

        # send() sends only what waits, the way that go says; after the first round, only what failed still waits.
        #   waiting                 the requests to send, by custom_id
        #   go                      "now": ordinary calls; "batch": a batch
        #   sleep                   waits between two looks at a batch
        #   lambda line: ...        a small function without a name: it gets
        #                           a log line
        #   log(f"{begin} {line}")  and logs it with begin in front
        sent = send(client, waiting, go, sleep, lambda line: log(f"{begin} {line}"))

        # We take the time the round took (sent.took, 0 for ordinary calls) off the time left.
        left -= sent.took

        # We log what send() said about the round (sent.said).
        log(f"    {sent.said}")

        # We count the answers that came, under the way they went: only those are billed.
        #   for result in ...values()   goes through the round's results
        #   result.type == "succeeded"  True for an answer, False for an
        #                               error or a request that expired
        #   sum(...)                    adds them up: each True counts as 1
        #   night.paid[go] += ...       adds that number to the count for go
        night.paid[go] += sum(result.type == "succeeded" for result in sent.results.values())

        # read_round() takes the results in and returns the requests that go out again; after the last round (tries == MAX_ROUNDS) none.
        waiting = read_round(night, waiting, sent.results, tries == MAX_ROUNDS, log)

        # If nothing waits, we leave the loop early with break.
        if not waiting:
            break

    # We end every document with file_night(): it checks the record and files it, or hands the document to a person.
    for document in night.made_of:
        file_night(night, document)

    # We return the night, with everything the rounds brought.
    return night


def read_round(night: Night, waiting: dict[str, dict], results: dict, last: bool, log) -> dict[str, dict]:
    """Takes the results of one round in. Returns the requests that go out again: none after the last round."""
    again, lines = {}, []
    for custom_id, params in waiting.items():  # what was sent, not what came back: so no document gets lost
        document = night.document(custom_id)
        night.asked[document] += 1
        whole = custom_id == document  # a page alone has no total or no date: only the joined record can be checked
        got = read_result(results.get(custom_id), partial(check, text=text_of(document)) if whole else lambda record: [])
        if got.record:
            night.records[custom_id] = got.record
            second = custom_id in night.first
            night.first.setdefault(custom_id, got)
            if second or not got.found or got.record["conflict_detected"]:
                continue
        why = got.why or got.found[0].pattern
        words, requests = ("a person", {}) if last else instead(custom_id, params, got, document)
        lines.append(f"    {custom_id:<14}{why} -> {words}")
        if not requests:
            tries = f" after {MAX_ROUNDS} tries" if last else ""
            give_up(night, custom_id, ": ".join(filter(None, (f"no record{tries}, {why}", got.detail))))
        elif custom_id not in requests:
            night.made_of[document] = list(requests)
        again |= requests
    usable = f"{len(waiting) - len(lines)} results can be used, {len(lines)} can't" if lines else f"all {len(waiting)} can be used"
    log(f"[5] {usable}")
    for line in lines:
        log(line)
    return {i: params for i, params in again.items() if night.document(i) not in night.person}


def give_up(night: Night, custom_id: str, why: str) -> None:
    """A person takes the document. If there is a record with an error in it, file_night() hands that one over."""
    if custom_id not in night.records:
        night.person[night.document(custom_id)] = why


def file_night(night: Night, document: str) -> None:
    """The same end as after an ordinary call: Task 4.4 checks the record, and says where it goes."""
    if document in night.person:
        store.hand_over(document, night.person[document])
        return
    ids, look = night.made_of[document], partial(check, text=text_of(document))
    record = join([night.records[i] for i in ids]) if len(ids) > 1 else night.records[ids[0]]
    first = night.first.get(document, Answer(record, look(record)))
    night.read[document] = Checked(record, first.record, first.found, look(record), night.asked[document])
    log_findings(document, night.read[document])
    file_checked(document, night.read[document])


def main() -> None:
    import time

    from batches import old_desk
    from claude_env import LIVE, get_client
    from demo.batch_day import EIGHT_O_CLOCK, BatchAPI
    from explain import explained

    say = explained({
        1: "Results come back in any order. By position, a document gets the record of another one.",
        2: "When is the result needed? Under 25 hours, or with tools of ours on the way, it goes now.",
        3: "Nobody can merge before this one is there. So it goes now, with a time limit.",
        4: "One request per document, named after it. ended means finished, not that all worked.",
        5: "Each result is found by its name. The cause says what changes before it goes out again.",
        6: "Only what failed goes again: in a batch if 25 hours are left, else as ordinary calls.",
        7: "Count back with the full 24 hours. What is left is for the requests that failed.",
        8: "A new prompt goes to a few documents as calls first. The batch is built only if all pass.",
    })
    print(f"{CHANGE} waits for its review, and {len(TODAY)} documents came in.\n")
    print("BEFORE, all of it in one batch at 8 PM, because a batch\ncosts half:")
    old = old_desk.send_everything(BatchAPI(EIGHT_O_CLOCK, minutes=52), CHANGE, TODAY)
    say(f"[1] matched by position: {len(old_desk.in_place(old))} of {len(old.names)} in the right place")
    document, record = old_desk.swapped(old)
    print(f"    {document} got {record['supplier']} {record['invoice_number']}, {shown(record['stated_total'])}")
    print(f"    some failed, so all {len(old.names)} again: {old_desk.paid_twice(old)} are paid twice")
    print(f"    still too long: {', '.join(old_desk.failed_twice(old)) or 'nothing'}")
    print(f"    {CHANGE}: ready after {in_words(old.batch.ended_at - old.batch.created_at)}. It can be 24 hours")
    print("What is wrong: a developer waits for a batch, and nobody\ncan say which result belongs to which document.")

    print("\nAFTER, first ask when the result is needed:")
    paths = {work: way(work.needed_in, work.own_tools) for work in MONTH}
    say(f"[2] {'a made-up month':<21}{'needed in':<12}{'way':<8}cost")
    for work, go in paths.items():
        print(f"    {work.name:<21}{in_words(work.needed_in):<12}{go:<8}{shown(cost(work, go))}")
    bill, before = sum(cost(work, go) for work, go in paths.items()), sum(cost(work, NOW) for work in MONTH)
    print(f"    together {shown(bill)}, not {shown(before)}")
    print(f"    now, for its own tools: {', '.join(work.name for work in MONTH if work.own_tools)}")

    store.reset()
    client, sleep = (get_client([]), time.sleep) if LIVE else (BatchAPI(), lambda seconds: None)
    reviewed = review_now(client, CHANGE)
    said = f"reviewed, {len(store.COMMENTS[CHANGE])} comments" if reviewed else "no review, the merge stays closed"
    say(f"[3] {CHANGE}: {said}")
    gap = every(PROMISE)
    night = run_night(client, TODAY, PROMISE - timedelta(hours=gap), sleep, say)
    if night.asked.total() == len(TODAY):
        say("[6] nothing goes out again")
    for document, got in night.read.items():
        if (pages := len(night.made_of[document])) > 1:
            print(f"    {document}: {pages} pages joined, {len(got.record['lines'])} lines, {shown(got.record['stated_total'])}")

    pay_run = datetime(2026, 4, 2, 14)
    say("[7] the pay run is at 2 PM. The day before, a batch at")
    for sent in (datetime(2026, 4, 1, 20), datetime(2026, 4, 1, 14), datetime(2026, 4, 1, 13)):
        print(f"    {sent.hour - 12} PM{'':<10}{for_repairs(slack(pay_run - sent))}")
    print(f"    An invoice may take {hours(PROMISE)} hours. A batch every")
    for wait in (24, 6, gap):
        print(f"    {wait} hours".ljust(18) + for_repairs(slack(PROMISE, timedelta(hours=wait))))

    ends = Counter(outcome(d, night.read[d].record if d in night.read else None, []) for d in TODAY)
    shares = [f"{n} {'for ' if end == 'a person' else ''}{end}" for end, n in ends.items()]
    print(f"\n{len(TODAY)} documents: {', '.join(shares)}")
    print(f"on the pay list: {len(store.PAY_LIST)} invoices, {shown(sum(record['total'] for record in store.PAY_LIST))}")
    print(f"sent: {night.asked.total()} requests. Paid: " + ", ".join(
        f"{n} at {'half the' if go == BATCH else 'the full'} price" for go, n in night.paid.items()))
    for item in store.HANDOVERS:
        wrapped(f"to a person: {item['what']}, {item['reason']}")

    print("\nNEXT, one rule more for tomorrow's prompt:")
    print(f'    "{DAY_FIRST}"')
    today = {d: night.first[d] for d in SAMPLE if d in night.first}
    tried = try_on_sample(client, TOMORROW)
    say(f"[8] tried on {len(tried)} documents first, as ordinary calls")
    print(f"    first answers that pass: {len(passed(today))} of {len(today)} today,"
          f" {len(passed(tried))} of {len(tried)} now")
    for document, got in tried.items():
        if document not in passed(tried):
            print(f"    {document:<13}{got.why or got.found[0].pattern}")
    batch = full_batch(TOMORROW, TODAY, tried)
    print(f"    tomorrow's batch: {len(batch)} requests, the new prompt" if batch else "    no batch yet: fix the prompt first")
    if not LIVE:
        print("\nScripted replies and times (demo/batch_day.py): they show\nwhat the code sends and does, not how fast a batch is.")


if __name__ == "__main__":
    main()
