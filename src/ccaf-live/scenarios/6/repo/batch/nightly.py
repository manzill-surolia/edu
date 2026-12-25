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

# Each split document's id -> its pages' custom_ids: {"MS-900": ["MS-900-p1", "MS-900-p2"]}.
SplitPages = dict[str, list[str]]


@dataclass
class Night:
    """What a night's run leaves behind."""
    records: dict[str, dict] = field(default_factory=dict)
    no_record: dict[str, str] = field(default_factory=dict)  # document id -> why the batches gave none
    pages: SplitPages = field(default_factory=dict)  # split document -> its pages' custom_ids
    sent: int = 0  # requests, over all batches


# run_night(): sends the night's documents as batches, and sends again only what failed.
#   def run_night(...)         makes a function with this name; main() below
#                              and tests/test_batch.py run it
#   batches                    input: client.messages.batches, or the
#                              ScriptedBatches of demo/batch_results.py
#   documents: dict[str, str]  input: each document's id -> its text,
#                              {"KB-2041": "...", "MS-900": "..."}
#   log=quiet                  where the log goes; quiet writes it nowhere
#   -> Night                   returns a Night: the records, the documents
#                              with none, the split pages, the count sent
def run_night(batches, documents: dict[str, str], log=quiet) -> Night:
    # We make an empty Night(), which will keep the records, the documents with no record, the split pages and the count of requests sent.
    night = Night()

    #   Good practice: send work nobody needs right away through the Batch API at half the price, and set each request's custom_id to its input's own id.

    #   Bad practice: using custom_ids that don't name the input, and keeping no map: results come back in any order, so you can't tell which record is whose.

    # Step 1:

    # For each document we build one request under its document id, which becomes its custom_id (the braces are a short for loop that builds a dict).
    #   for doc_id, text in ...     goes through each id and its text
    #   documents.items()           the pairs: ("KB-2041", its text), ...
    #   with_examples(text)         the text with the worked examples first
    #   request_params(..., [...])  the request's body, with CONFIDENT_TOOL
    #   {doc_id: ...}               a dict: "KB-2041" -> its request
    pending = {doc_id: request_params(with_examples(text), [CONFIDENT_TOOL]) for doc_id, text in documents.items()}

    # We log how many requests there are and their ids: "[1] 6 requests: KB-2041, FP-118, ...".
    #   len(pending)        how many requests: 6
    #   ', '.join(pending)  the dict's keys on one line, with commas
    log(f"[1] {len(pending)} requests: {', '.join(pending)}")

    # We send at most MAX_BATCHES (3) batches; number counts 1, 2, 3 (range(1, MAX_BATCHES + 1)).
    for number in range(1, MAX_BATCHES + 1):
        #   Good practice: poll a batch now and then until processing_status is "ended", plan for up to 24 hours, and then still check every result.

        #   Bad practice: using a batch for work someone needs now, or its results unchecked once it ends: it can take a day, and some requests may have errored or expired.

        # Step 2:

        # batches.create() makes the batch: one request per pending item, each a dict with its custom_id and its params (the brackets are a short for loop).
        #   for i, p in pending.items()    each custom_id and its params
        #   {"custom_id": i, "params": p}  one request: "KB-2041", its body
        #   requests=[...]                 the list of them, in order
        batch = batches.create(requests=[{"custom_id": i, "params": p} for i, p in pending.items()])

        # night.sent counts the requests over all batches, to show how few go a second time.
        night.sent += len(pending)

        # We ask for the batch again with batches.retrieve(batch.id), which gives its processing_status now.
        batch = batches.retrieve(batch.id)

        # Until the processing_status says "ended", we wait and ask again.
        while batch.processing_status != "ended":
            # We wait 30 seconds (time.sleep), because a batch can take up to 24 hours.
            time.sleep(30)

            # We ask for the batch again, and the while line looks at its new processing_status.
            batch = batches.retrieve(batch.id)

        # We log the batch's number, how many requests went in it and its processing_status: "[2] batch 1: 6 sent, ended".
        log(f"\n[2] batch {number}: {len(pending)} sent, {batch.processing_status}")

        #   Good practice: match each batch result to its request by custom_id, never by position, and check each one for a real record before you use it.

        #   Bad practice: matching results to documents by their order: batch results can come back in any order, so records end up under the wrong document.

        # Step 3:

        # We start an empty dict failed, which will keep each failed custom_id with the reason it failed.
        failed = {}

        # batches.results(batch.id) gives the results in any order, and we go through them one by one.
        for entry in batches.results(batch.id):
            # failure(entry.result) reads why the request gave no record ("too long", "expired"), or gives "" when it did.
            why = failure(entry.result)

            # We log the custom_id and the reason, or "ok" when why is empty: "[3]   MS-900     too long".
            #   {entry.custom_id:<10}  the custom_id, 10 characters wide
            #   why or 'ok'            why when it has text, else "ok"
            log(f"[3]   {entry.custom_id:<10} {why or 'ok'}")

            # If the request failed, we keep its reason in failed under its custom_id, for the changes below.
            if why:
                failed[entry.custom_id] = why
            else:
                # If not, the result becomes a record under the same custom_id in night.records.
                #   entry.result.message  the model's reply to this request
                #   read_call(...)[0]     the tool call in that reply
                #   to_record(...)        the record made from the call
                night.records[entry.custom_id] = to_record(read_call(entry.result.message)[0])

        #   Good practice: resubmit only the failed requests, each with its fix, so you never pay again for results you already have.

        #   Bad practice: resending the whole batch after a few failures: you pay twice for the good results, and failed ones sent unchanged fail again.

        # Step 5:

        # We start an empty dict resend, which will collect the changed requests for the next batch.
        resend = {}

        # We go through each failed custom_id and its reason (items() gives both).
        for custom_id, why in failed.items():
            # fixed_requests() gives the changed requests for this failure, by its cause.
            #   pending[custom_id]            the request that failed
            #   documents.get(custom_id, "")  its text; "" for a page
            changed = fixed_requests(custom_id, why, pending[custom_id], documents.get(custom_id, ""))

            # We log the custom_id, its reason and the new custom_ids: "[4]   MS-900: too long -> MS-900-p1, MS-900-p2".
            #   ', '.join(changed)  the new custom_ids; "" for none
            #   ... or 'a person'   "a person" when that text is empty
            log(f"[4]   {custom_id}: {why} -> {', '.join(changed) or 'a person'}")

            # We add the changed requests to resend (`|=` merges one dict into another).
            resend |= changed

            # If there is no changed request, no change can help: we keep the reason in night.no_record, and a person takes it.
            if not changed:
                night.no_record[custom_id] = why
            elif custom_id not in changed:
                # A split document's own id is not among the new ones, so we keep its pages' custom_ids in night.pages (list(changed)), to join them later.
                night.pages[custom_id] = list(changed)

        # We log how many requests go into the next batch: "[5] to resubmit: 4".
        log(f"[5] to resubmit: {len(resend)}")

        # The next batch holds only the resubmitted requests.
        pending = resend

        # If there are none, the night's batches are done, and break leaves the loop.
        if not pending:
            break

    # Whatever still fails after MAX_BATCHES batches goes to a person too: each custom_id left gets the same reason in night.no_record.
    #   dict.fromkeys(pending, f"...")  each custom_id left -> that reason
    #   night.no_record |= ...          adds them to night.no_record
    night.no_record |= dict.fromkeys(pending, f"still failing after {MAX_BATCHES} batches")

    # We go through each split document and the custom_ids of its pages: "MS-900" and ["MS-900-p1", "MS-900-p2"].
    for doc_id, ids in night.pages.items():
        # We start an empty dict kept, for the reasons of everything that is not one of this document's pages.
        kept = {}

        # We go through each custom_id in night.no_record and its reason.
        for custom_id, why in night.no_record.items():
            # If the custom_id is not one of this document's pages, we keep it with its reason.
            if custom_id not in ids:
                kept[custom_id] = why

        # night.no_record becomes kept: the pages are dropped, because the whole document is judged instead.
        night.no_record = kept

        # join(doc_id, ids, night.records, log) takes the pages' records out of night.records and gives the whole record, or None when a page is missing.
        record = join(doc_id, ids, night.records, log)

        # If there is a whole record, we keep it under the document's id.
        if record:
            night.records[doc_id] = record
        else:
            # If not, a page is missing, so the document goes to a person with that reason.
            night.no_record[doc_id] = "a page is missing"

    # We return the Night, with its records and the documents that have none.
    return night


# hand_over(): the morning after, sends each document down the usual path.
#   def hand_over(...)         makes a function with this name; main() below
#                              and tests/test_batch.py run it
#   client                     the connection to the model, for retries
#   night: Night               input: what run_night() left behind
#   documents: dict[str, str]  input: each document's id -> its text,
#                              {"KB-2041": "...", "MS-900": "..."}
#   router: Router             input: sends each document to the ledger
#                              or to a person (review/routing.py)
#   log=quiet                  where the log goes; quiet writes it nowhere
#   -> None                    returns nothing: the router keeps it all
def hand_over(client, night: Night, documents: dict[str, str], router: Router, log=quiet) -> None:
    # We log an empty line, to set the morning apart from the night.
    log("")

    # We go through each document's id and its text (source).
    for doc_id, source in documents.items():
        #   Good practice: match the API to who is waiting: batches for work that can wait a day, ordinary calls for a retry needed now, and the same checks for both.

        #   Bad practice: sending the morning's retries as one more batch, or letting batch records skip the checks: the fix may come tomorrow, or wrong values get posted.

        # Step 7:

        # We look up the night's record for this document in night.records; get() gives None when there is none.
        record = night.records.get(doc_id)

        # If the night gave this document a record, it takes the usual path.
        if record:
            # If it is a split document, it gets no retry (0): it is too long for one ordinary call.
            if doc_id in night.pages:
                retries = 0
            else:
                # If not, it gets the usual MAX_RETRIES (2).
                retries = MAX_RETRIES

            # process() checks the record, retries with ordinary calls while that can help, and routes it to the ledger or a person.
            done = process(client, router, doc_id, source, record, max_retries=retries)
        else:
            # If not, there is no record at all: we make a Checked with no record and the reason from night.no_record, so a person types the document in.
            #   Checked(None, ...)      a result with no record in it
            #   "a person types it in"  its outcome
            #   [f"no record (...)"]    its problem: "no record (expired)"
            done = Checked(None, "a person types it in", [f"no record ({night.no_record[doc_id]})"])

            # router.route(doc_id, done, source) puts it in front of a person.
            router.route(doc_id, done, source)

        # We log the document's id, padded to 10 characters, and how its path ended (done.outcome): "[7] KB-2041    passed the checks".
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
