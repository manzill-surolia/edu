"""
Sends the requests and collects the results by custom_id.

  - As a batch at half price, or one by one when time is short.
"""

from __future__ import annotations

import time
from collections import Counter
from types import SimpleNamespace

from claude_env import LIVE
from extraction.extract import ask, request_for
from extraction.few_shot import with_examples


#   Good practice: try a request on a few single documents before you send it as a batch, because a batch reports a broken request only after the whole batch has ended.

#   Bad practice: sending an untested request for 100 documents at once: one mistake in it fails every entry, and you may not find out for up to 24 hours.

# build(): makes one batch request for one paper under its custom_id.
#   def build(...)   makes a function with this name; process() in
#                    batch/pipeline.py runs it for every paper
#   custom_id: str   input: the paper's id, "paper-007"
#   document: str    input: the paper's text, "Title: ...\n..."
#   max_tokens: int  input: the reply's upper limit, in tokens
#   = 16000          when it is left out: 16000
#   -> dict          returns the request: its custom_id and params
def build(custom_id: str, document: str, max_tokens: int = 16000) -> dict:
    # Step 1:

    # ask(document) wraps the paper in <document> tags and asks for one record_study call.
    content = ask(document)

    # with_examples() gives the system prompt with its worked examples.
    system = with_examples()

    # request_for(content, system, max_tokens=...) makes the params of one Messages API request.
    params = request_for(content, system, max_tokens=max_tokens)

    # We return the request: the paper's custom_id, so its result can be found again, and its params.
    return {"custom_id": custom_id, "params": params}


# run_batch(): submits the requests as one batch and waits for it to end.
#   def run_batch(...)     makes a function with this name; process() in
#                          batch/pipeline.py runs it for a batch round
#   client                 the connection to the model
#   requests: list[dict]   input: the requests from build(), 100 of them
#   log=lambda line: None  where the log goes; by default nowhere
#   -> tuple[dict, float]  returns the results by custom_id, and the
#                          hours the batch took
def run_batch(client, requests: list[dict], log=lambda line: None) -> tuple[dict, float]:
    # We send all requests as one batch with client.messages.batches.create(); it comes back with the batch's id.
    batch = client.messages.batches.create(requests=requests)

    # If LIVE is set, we note that we check once a minute.
    if LIVE:
        checking_note = ", checking once a minute"
    else:
        # If not, the note stays empty.
        checking_note = ""

    # We print the batch id, how many requests went out, and the note.
    log(f"[1] {batch.id}: {len(requests)} requests submitted{checking_note}")

    # We ask again and again (while True) until the batch has ended.
    while True:
        # We ask for the batch again with retrieve(batch.id), to see its processing_status now.
        batch = client.messages.batches.retrieve(batch.id)

        # If its processing_status is "ended", every request has a result, and break leaves the loop.
        if batch.processing_status == "ended":
            break

        # If not, we wait 60 seconds with time.sleep() before we ask again.
        time.sleep(60)

    #   Good practice: give every batch request a unique custom_id and match each result by it, never by position, because batch results can come back in any order.

    #   Bad practice: taking the third result as the third document's: results are not in the order they were sent, so one record is filed under another document.

    # Step 2:

    # We read every result of the batch with client.messages.batches.results(batch.id) and keep them in a list.
    entries = list(client.messages.batches.results(batch.id))

    # We store each result under its custom_id, so a result is found by its paper, never by its place in the list (the braces are a short for loop that builds a dict).
    #   {...: ... for entry in entries}  a dict with one key per entry
    #   entry.custom_id                  the key: a paper id, "paper-007"
    #   entry.result                     the value: what came back for it
    results = {entry.custom_id: entry.result for entry in entries}

    # The batch's own times, created_at to ended_at, give the hours it took, which count against the deadline.
    #   batch.ended_at - batch.created_at  how long it ran, a timedelta
    #   .total_seconds()                   that time in seconds
    #   / 3600                             in hours: 3600 seconds an hour
    hours = (batch.ended_at - batch.created_at).total_seconds() / 3600

    # We print the hours (`:.1f` shows one decimal) and the custom_id of the first result that came back.
    log(f"[2] ended after {hours:.1f} h; first result: {entries[0].custom_id}")

    # We start an empty list for the type of each result.
    result_types = []

    # We go through the results one by one.
    for result in results.values():
        # We add its type, such as "succeeded" or "errored", to result_types.
        result_types.append(result.type)

    # Counter counts how many results have each type: {"errored": 4, "succeeded": 96}.
    type_counts = Counter(result_types)

    # sorted() puts the (type, count) pairs in the order of the type's name.
    counted_types = sorted(type_counts.items())

    # We start an empty list for one short text per type.
    count_texts = []

    # We go through the types with their counts (each pair fills kind and n).
    for kind, n in counted_types:
        # We add a text such as "96 succeeded".
        count_texts.append(f"{n} {kind}")

    # join puts the texts on one line, with a comma between them.
    counts_line = ", ".join(count_texts)

    # We print that line, indented by four spaces.
    log("    " + counts_line)

    # We return the results by custom_id and the hours.
    return results, hours


def run_now(client, requests: list[dict], log=lambda line: None) -> tuple[dict, float]:
    """The same requests through the Messages API: full price, but minutes instead of up to 24 hours."""
    results, start = {}, time.monotonic()
    for r in requests:
        try:
            # Streamed: the SDK refuses a large max_tokens without it,
            # because the call could take over 10 minutes.
            with client.messages.stream(**r["params"]) as stream:
                results[r["custom_id"]] = SimpleNamespace(type="succeeded", message=stream.get_final_message())
        except Exception as exc:  # noqa: BLE001 - any API error becomes a result, as it does in a batch
            error = SimpleNamespace(type=getattr(exc, "type", None) or "api_error")
            results[r["custom_id"]] = SimpleNamespace(type="errored", error=SimpleNamespace(error=error))
    log(f"    {len(requests)} requests sent through the Messages API")
    return results, (time.monotonic() - start) / 3600
