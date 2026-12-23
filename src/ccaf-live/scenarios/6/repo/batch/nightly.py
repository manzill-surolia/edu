"""
S6.5 · Batch API: match by custom_id, resubmit only failures
Domain 4 · Prompt Engineering & Structured Output (20%)

WHAT THE EXAM TESTS
  - The Batch API costs 50% less and can take up to 24 hours, with no
    latency SLA. Use it for work nobody is waiting for, like a night's
    invoices.
  - How often to send a batch? For a 30-hour deadline, every 4 hours: a
    document waits up to 4 hours to be sent and up to 24 for its result.
  - Results come back in any order. custom_id ties each one to its
    document.
  - Resubmit only the failed requests, with a change where the cause
    needs one (split a document that is too long).
  - Nobody can run YOUR tools in the middle of a batch request, so a
    validation retry (S6.4) is a later request. (Anthropic's own server
    tools do run inside one.)

KEY IDEAS
  - "succeeded" means the request ran, not that the record is complete.
    A reply cut off by max_tokens counts as succeeded too, so check
    stop_reason here as well.
  - Try the prompt on a few documents before you send thousands.
  - Distractor: "a few requests failed, so resubmit the whole batch".
    Wrong: you pay twice for every record you already have.
  - Distractor: "results come back in the order they were sent". Wrong:
    match by position, and one supplier gets another one's amounts.
  - Distractor: "use a batch for a check that a clerk is waiting for, it
    is usually fast". Wrong: it may take 24 hours. Use ordinary calls
    when someone waits.

RUN
  python -m batch.nightly          scripted results, no key needed
  python -m batch.nightly --live   up to 3 real batches, each often
                                   minutes and at most 24 hours
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from batch.failures import failure, fixed_requests
from batch.split import join
from extraction.extract import quiet, read_call, request_params
from extraction.few_shot import with_examples
from review.routing import Router, process
from schemas.tools import CONFIDENT_TOOL, to_record
from validation.retry import MAX_RETRIES, Checked

MAX_BATCHES = 3


@dataclass
class Night:
    """What a night's run leaves behind."""
    records: dict[str, dict] = field(default_factory=dict)
    no_record: dict[str, str] = field(default_factory=dict)  # document id -> why the batches gave none
    pages: dict[str, list[str]] = field(default_factory=dict)  # split document -> its pages' custom_ids
    sent: int = 0  # requests, over all batches


def run_night(batches, documents: dict[str, str], log=quiet) -> Night:
    """`batches` is client.messages.batches, `documents` is {document id: its text}."""
    night = Night()

    # Step 1: One request per document, with the document's own id as custom_id. The body is the one an
    # ordinary call uses. An id may hold letters, digits, - and _, up to 64 characters.
    pending = {doc_id: request_params(with_examples(text), [CONFIDENT_TOOL]) for doc_id, text in documents.items()}
    log(f"[1] {len(pending)} requests: {', '.join(pending)}")

    for number in range(1, MAX_BATCHES + 1):
        # Step 2: Send, then wait for "ended". That says every request is finished, not that every one
        # worked. There is nothing to stream, so check once in a while.
        batch = batches.create(requests=[{"custom_id": i, "params": p} for i, p in pending.items()])
        night.sent += len(pending)
        while (batch := batches.retrieve(batch.id)).processing_status != "ended":
            time.sleep(30)
        log(f"\n[2] batch {number}: {len(pending)} sent, {batch.processing_status}")

        # Step 3: Read each result by its custom_id. The order they arrive in means nothing.
        failed = {}
        for entry in batches.results(batch.id):
            why = failure(entry.result)
            log(f"[3]   {entry.custom_id:<10} {why or 'ok'}")
            if why:
                failed[entry.custom_id] = why
            else:
                night.records[entry.custom_id] = to_record(read_call(entry.result.message)[0])

        # Step 5: The next batch holds only the failures. Records we already have are not paid for twice.
        resend = {}
        for custom_id, why in failed.items():
            changed = fixed_requests(custom_id, why, pending[custom_id], documents.get(custom_id, ""))
            log(f"[4]   {custom_id}: {why} -> {', '.join(changed) or 'a person'}")
            resend |= changed
            if not changed:
                night.no_record[custom_id] = why
            elif custom_id not in changed:
                night.pages[custom_id] = list(changed)
        log(f"[5] to resubmit: {len(resend)}")
        pending = resend
        if not pending:
            break
    night.no_record |= dict.fromkeys(pending, f"still failing after {MAX_BATCHES} batches")

    for doc_id, ids in night.pages.items():
        night.no_record = {i: why for i, why in night.no_record.items() if i not in ids}
        if record := join(doc_id, ids, night.records, log):
            night.records[doc_id] = record
        else:
            night.no_record[doc_id] = "a page is missing"
    return night


def hand_over(client, night: Night, documents: dict[str, str], router: Router, log=quiet) -> None:
    """The morning after: the night's documents join the path of every other document (review/routing.py)."""
    log("")
    for doc_id, source in documents.items():
        # Step 7: Check, retry, route, post: the same function as for a single document. A retry is an ordinary call,
        # because one more batch could take 24 hours more. A split document gets none: it is too long for one call.
        if record := night.records.get(doc_id):
            retries = 0 if doc_id in night.pages else MAX_RETRIES
            done = process(client, router, doc_id, source, record, max_retries=retries)
        else:
            done = Checked(None, "a person types it in", [f"no record ({night.no_record[doc_id]})"])
            router.route(doc_id, done, source)
        log(f"[7] {doc_id:<10} {done.outcome}")


def main() -> None:
    from claude_env import LIVE, get_client
    from demo.batch_results import NIGHT, RETRIES, SCRIPT, ScriptedBatches
    from documents.reader import read_document
    from downstream.ledger import Ledger
    from explain import explained
    from review.calibration import calibrate, load_log

    say = explained({
        1: "Nobody is waiting, so the documents go as a batch at half the price. Each request's custom_id is its document's id.",
        2: "A batch can take 24 hours, so the code checks now and then. The status ended doesn't mean that all of it worked.",
        3: "Results come back in any order, so each one is matched to its document by custom_id, never by position.",
        4: "The cause decides the fix: split a long document, give an unfinished reply more room, send an expired request again.",
        5: "Only the failures go into the next batch, so nobody pays twice for a record that is already there.",
        6: "The total is on the last page and the lines are on all of them, so only the joined record can be checked.",
        7: "Now the usual path: check, retry, then the ledger or a person. Retries are ordinary calls: a batch can take a day.",
    })
    client = get_client(RETRIES)
    if LIVE:
        batches = client.messages.batches  # these documents are short, so expect no "too long" here
    else:
        print("(MS-900 is short here; the script plays a scan of\nhundreds of pages, longer than Claude's context window)\n")
        batches = ScriptedBatches(SCRIPT)
    documents, router = {doc_id: read_document(doc_id) for doc_id in NIGHT}, Router(calibrate(load_log()), Ledger())
    night = run_night(batches, documents, log=say)
    hand_over(client, night, documents, router, log=say)

    print(f"\nrequests in batches: {night.sent}")
    print(f"in the ledger: {len(router.ledger.entries)}   waiting for a person: {len(router.queue)}")
    for item in router.queue:
        print(f"  {item['doc_id']}: {'; '.join(item['reasons'])}")


if __name__ == "__main__":
    main()
