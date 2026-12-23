"""
S6.5 · Message Batches: match by custom_id, resubmit only the failures
Scenario 6 · Structured Data Extraction

WHAT THE EXAM TESTS
  - The Batch API costs 50% less and can take up to 24 hours. Use it for work nobody is waiting for, like a night's
    invoices. Use ordinary calls when someone is waiting.
  - Results come back in any order. custom_id ties each one to its document.
  - Resubmit only the failed requests, each changed to fix its cause (split a document that is too long).
  - Nobody can run YOUR tools in the middle of a batch request, so a validation retry (S6.4) is a later request.
    (Anthropic's own server tools, such as web search, do run inside one.)

EXAM TRAP
  Resubmitting the whole batch because a few requests failed, or matching results to documents by position.

ALSO KNOW
  "succeeded" means the request ran, not that the record is complete. A reply cut off by max_tokens counts as
  succeeded too, so check stop_reason here as well. Try the prompt on a few documents before sending thousands.

RUN
  python 05_batch.py          scripted results, no key needed
  python 05_batch.py --live   sends real batches and waits: often minutes, at most 24 hours each, 3 batches
"""

from __future__ import annotations

import time

from claude_env import LIVE, get_client
from documents import DOCUMENTS, label
from extractor import as_document, read_record, request_params, total_gap
from scripted_batches import ScriptedBatches, errored, expired, succeeded

NIGHT = ["KB-2041", "FP-118", "GS-77", "HH-005518", "TW-1128", "MS-900"]
MAX_BATCHES = 3
part_of: dict[str, str] = {}  # custom_id -> document id, for documents we had to split


def failure(result) -> str:
    """Why a request gave no usable record, or "" if it did."""
    if result.type == "succeeded":
        return read_record(result.message)[1]
    if result.type == "errored":
        error = result.error.error
        too_long = error.type == "request_too_large" or "too long" in error.message
        return "too long" if too_long else error.type
    return result.type  # expired, or canceled


def fixed_requests(custom_id: str, why: str, params: dict) -> dict[str, dict]:
    # Step 4: The cause decides the change. Sending an identical request only makes sense when the
    # cause was on the server or the 24 hours ran out. An empty result means: a person takes this one.
    if why == "too long" and custom_id in DOCUMENTS and "\f" in DOCUMENTS[custom_id]:
        pages = DOCUMENTS[custom_id].split("\f")
        parts = {f"{custom_id}-p{n}": request_params(as_document(page)) for n, page in enumerate(pages, 1)}
        part_of.update(dict.fromkeys(parts, custom_id))
        return parts
    if why == "max_tokens":
        return {custom_id: params | {"max_tokens": params["max_tokens"] * 2}}
    if why in ("expired", "api_error", "overloaded_error", "timeout_error", "rate_limit_error",
               "schema_enforcement_failed", "no tool call"):
        return {custom_id: params}
    return {}


def merge(parts: list[dict]) -> dict:
    """One record from the pages of one document: all the lines, and the first page that states each field."""
    merged = {name: next((p[name] for p in parts if p[name] is not None), None) for name in parts[0]}
    return merged | {"lines": [line for p in parts for line in p["lines"]]}


def run(batches) -> None:
    # Step 1: One request per document, with the document's own id as custom_id. The body is the one an
    # ordinary call uses. An id may hold letters, digits, - and _, up to 64 characters.
    pending = {doc_id: request_params(as_document(DOCUMENTS[doc_id])) for doc_id in NIGHT}
    print(f"[1] {len(pending)} requests: {', '.join(pending)}")
    done: dict[str, dict] = {}
    for_person: list[str] = []
    sent = 0

    for number in range(1, MAX_BATCHES + 1):
        # Step 2: Send, then wait for "ended". That says every request is finished, not that every one
        # worked. There is nothing to stream, so check once in a while.
        batch = batches.create(requests=[{"custom_id": i, "params": p} for i, p in pending.items()])
        sent += len(pending)
        while (batch := batches.retrieve(batch.id)).processing_status != "ended":
            time.sleep(30)
        print(f"\n[2] batch {number}: {len(pending)} sent, {batch.processing_status}")

        # Step 3: Read each result by its custom_id. The order they arrive in means nothing.
        failed = {}
        for entry in batches.results(batch.id):
            why = failure(entry.result)
            print(f"[3]   {entry.custom_id:<10} {why or 'ok'}")
            if why:
                failed[entry.custom_id] = why
            else:
                done[entry.custom_id] = read_record(entry.result.message)[0]

        # Step 5: The next batch holds only the failures. Records we already have are not paid for twice.
        resend = {}
        for custom_id, why in failed.items():
            changed = fixed_requests(custom_id, why, pending[custom_id])
            print(f"[4]   {custom_id}: {why} -> {', '.join(changed) or 'a person'}")
            resend |= changed
            if not changed:
                for_person.append(custom_id)
        print(f"[5] to resubmit: {len(resend)}")
        pending = resend
        if not pending:
            break
    for_person += pending  # whatever still fails after the last batch

    # Step 6: Put split documents back together, pages in order, and check the result: the lines of all pages
    # must add up to the printed total. If a page is missing or the sum is off, a person takes the document.
    for doc_id in dict.fromkeys(part_of.values()):
        ids = [i for i, whole in part_of.items() if whole == doc_id]
        pages = [done.pop(i) for i in ids if i in done]
        for_person = [i for i in for_person if i not in ids]
        record = merge(pages) if len(pages) == len(ids) else None
        if record and total_gap(record) == 0:
            done[doc_id] = record
        else:
            for_person.append(doc_id)
        found = f"{len(record['lines'])} lines, off by {total_gap(record)}" if record else "a page is missing"
        print(f"\n[6] {doc_id}: {len(pages)} of {len(ids)} pages, {found}")
    print(f"[6] {len(done)} records, for a person: {', '.join(for_person) or 'none'}")
    print(f"    requests sent: {sent}")


# Scripted results. Batch 1 has four kinds of outcome; batch 2 holds only what failed, with its fix.
LINES = label("MS-900")["lines"]
SCRIPT = [
    {"KB-2041": succeeded(label("KB-2041")), "FP-118": succeeded(label("FP-118")), "GS-77": expired(),
     "HH-005518": succeeded(label("HH-005518")), "TW-1128": succeeded(stop_reason="max_tokens"),
     "MS-900": errored("invalid_request_error", "prompt is too long")},
    {"GS-77": succeeded(label("GS-77")), "TW-1128": succeeded(label("TW-1128")),
     "MS-900-p1": succeeded(label("MS-900", lines=LINES[:2], tax=None, total=None)),
     "MS-900-p2": succeeded(label("MS-900", lines=LINES[2:], issue_date=None, due_date=None, po_number=None))},
]

if __name__ == "__main__":
    if LIVE:
        run(get_client([]).messages.batches)  # these documents are short, so expect no "too long" here
    else:
        print("(MS-900 is short here; the script plays a scan of\nhundreds of pages that is over the size limit)\n")
        run(ScriptedBatches(SCRIPT))
