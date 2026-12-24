"""
Extract a night's documents through the Batch API.

Results are matched by custom_id; only the failures are sent again.
  - batch/failures.py decides the change for each failure.
  - batch/split.py splits a long document and joins its pages.
  - In the morning, the records take the path of every other document.

Run:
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


# We define run_night(): it sends the night's documents as batches and returns a Night (-> Night); batches is client.messages.batches, documents is {document id: its text}.
def run_night(batches, documents: dict[str, str], log=quiet) -> Night:
    # We make an empty Night(), which will keep the records, the documents with no record, the split pages and the count of requests sent.
    night = Night()

    #   Good practice: send work nobody needs right away through the Batch API at half the price, and set each request's custom_id to its input's own id.

    #   Bad practice: using custom_ids that don't name the input, and keeping no map: results come back in any order, so you can't tell which record is whose.

    # Step 1:

    # For each document we build one request with request_params(with_examples(text), [CONFIDENT_TOOL]), under its document id, which becomes its custom_id (the braces are a short for loop).
    pending = {doc_id: request_params(with_examples(text), [CONFIDENT_TOOL]) for doc_id, text in documents.items()}

    # We log how many requests there are and their ids (join puts the dict's keys on one line, with commas).
    log(f"[1] {len(pending)} requests: {', '.join(pending)}")

    # We send at most MAX_BATCHES (3) batches; number counts 1, 2, 3 (range(1, MAX_BATCHES + 1)).
    for number in range(1, MAX_BATCHES + 1):
        #   Good practice: poll a batch now and then until processing_status is "ended", plan for up to 24 hours, and then still check every result.

        #   Bad practice: using a batch for work someone needs now, or its results unchecked once it ends: it can take a day, and some requests may have errored or expired.

        # Step 2:

        # batches.create() makes the batch: one request per pending item, each a dict with its custom_id and its params (the brackets are a short for loop).
        batch = batches.create(requests=[{"custom_id": i, "params": p} for i, p in pending.items()])

        # night.sent counts the requests over all batches, to show how few go a second time.
        night.sent += len(pending)

        # batches.retrieve(batch.id) gives the batch's processing_status; until it says "ended", we wait 30 seconds (time.sleep) and ask again (`:=` keeps the answer in batch).
        while (batch := batches.retrieve(batch.id)).processing_status != "ended":
            time.sleep(30)

        # We log the batch's number, how many requests went in it and its processing_status.
        log(f"\n[2] batch {number}: {len(pending)} sent, {batch.processing_status}")

        #   Good practice: match each batch result to its request by custom_id, never by position, and check each one for a real record before you use it.

        #   Bad practice: matching results to documents by their order: batch results can come back in any order, so records end up under the wrong document.

        # Step 3:

        # We start an empty dict failed, which will keep each failed custom_id with the reason it failed.
        failed = {}

        # batches.results(batch.id) gives the results in any order, and we go through them one by one.
        for entry in batches.results(batch.id):
            # failure(entry.result) reads why the request gave no record, or gives "" when it did.
            why = failure(entry.result)

            # We log the custom_id, padded to 10 characters (:<10), and the reason, or "ok" when why is empty (why or 'ok').
            log(f"[3]   {entry.custom_id:<10} {why or 'ok'}")

            # A failure is kept in failed under its custom_id, for the changes below.
            if why:
                failed[entry.custom_id] = why
            else:
                # A success becomes a record under the same id: read_call(message)[0] takes its tool call, and to_record() turns that into the record.
                night.records[entry.custom_id] = to_record(read_call(entry.result.message)[0])

        #   Good practice: resubmit only the failed requests, each with its fix, so you never pay again for results you already have.

        #   Bad practice: resending the whole batch after a few failures: you pay twice for the good results, and failed ones sent unchanged fail again.

        # Step 5:

        # We start an empty dict resend, which will collect the changed requests for the next batch.
        resend = {}

        # We go through each failed custom_id and its reason (items() gives both).
        for custom_id, why in failed.items():
            # fixed_requests(custom_id, why, params, document) gives the changed requests, found by custom_id in pending and documents (get gives "" for a page's id).
            changed = fixed_requests(custom_id, why, pending[custom_id], documents.get(custom_id, ""))

            # We log the custom_id, its reason and the new custom_ids, or "a person" when there are none (join gives "" for an empty dict).
            log(f"[4]   {custom_id}: {why} -> {', '.join(changed) or 'a person'}")

            # We add the changed requests to resend (`|=` merges one dict into another).
            resend |= changed

            # No changed request means no change can help, so we keep the reason in night.no_record and a person takes it.
            if not changed:
                night.no_record[custom_id] = why
            elif custom_id not in changed:
                # A split document's own id is not among the new ones, so we keep its pages' custom_ids in night.pages (list(changed)), to join them later.
                night.pages[custom_id] = list(changed)

        # We log how many requests go into the next batch.
        log(f"[5] to resubmit: {len(resend)}")

        # The next batch holds only the resubmitted requests.
        pending = resend

        # When there are none, the night's batches are done, and break leaves the loop.
        if not pending:
            break

    # Whatever still fails after MAX_BATCHES batches goes to a person too: dict.fromkeys gives each custom_id left the same reason, and `|=` adds them to night.no_record.
    night.no_record |= dict.fromkeys(pending, f"still failing after {MAX_BATCHES} batches")

    # We go through each split document and the custom_ids of its pages.
    for doc_id, ids in night.pages.items():
        # We drop its pages from night.no_record, because the whole document is judged instead (the braces are a short for loop that builds a dict).
        night.no_record = {i: why for i, why in night.no_record.items() if i not in ids}

        # join(doc_id, ids, night.records, log) takes the pages' records out and gives the whole record; if there is one, we keep it under the document's id (`:=` keeps it in record).
        if record := join(doc_id, ids, night.records, log):
            night.records[doc_id] = record
        else:
            # Otherwise a page is missing, so the document goes to a person with that reason.
            night.no_record[doc_id] = "a page is missing"

    # We return the Night, with its records and the documents that have none.
    return night


# We define hand_over(): the morning after, it sends each of the night's documents down the path of every other document (review/routing.py), and returns nothing (-> None).
def hand_over(client, night: Night, documents: dict[str, str], router: Router, log=quiet) -> None:
    # We log an empty line, to set the morning apart from the night.
    log("")

    # We go through each document's id and its text (source).
    for doc_id, source in documents.items():
        #   Good practice: match the API to who is waiting: batches for work that can wait a day, ordinary calls for a retry needed now, and the same checks for both.

        #   Bad practice: sending the morning's retries as one more batch, or letting batch records skip the checks: the fix may come tomorrow, or wrong values get posted.

        # Step 7:

        # If the night gave this document a record (get gives None when it didn't), it takes the usual path (`:=` keeps the record in record).
        if record := night.records.get(doc_id):
            # A split document gets no retry (max_retries 0), because it is too long for one ordinary call; any other gets MAX_RETRIES (if ... else).
            retries = 0 if doc_id in night.pages else MAX_RETRIES

            # process(client, router, doc_id, source, record, max_retries=retries) checks it, retries while that can help, and routes it to the ledger or a person.
            done = process(client, router, doc_id, source, record, max_retries=retries)
        else:
            # No record at all: Checked(None, ...) carries the reason from night.no_record, so a person types the document in.
            done = Checked(None, "a person types it in", [f"no record ({night.no_record[doc_id]})"])

            # router.route(doc_id, done, source) puts it in front of a person.
            router.route(doc_id, done, source)

        # We log the document's id, padded to 10 characters, and how its path ended (done.outcome).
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
