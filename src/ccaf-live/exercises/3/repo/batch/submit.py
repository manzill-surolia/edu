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


def build(custom_id: str, document: str, max_tokens: int = 16000) -> dict:
    # Step 1: Submit a batch of 100 documents using the Message Batches API: one request per paper, its id as custom_id.
    #
    #   A batch is one upload of many requests, done at half the price within up to 24 hours. Its results come back as one long list, and the only thing that ties a result to its paper is the custom_id it was sent with: paper-001 is sent as paper-001, so its record is found again whatever comes back first. A mistake in the request shows only in the results, after the whole batch has ended, so every paper gets a request that was already tried on single papers.
    #
    #   Good practice: try a request on a few single documents before you send it as a batch, because a batch reports a broken request only after the whole batch has ended.
    #   Bad practice: sending an untested request for 100 documents at once: one mistake in it fails every entry, and you may not find out for up to 24 hours.
    #
    #   So each paper becomes one entry with its id and the very request extraction/few_shot.py measured, worked examples included: build(custom_id, document, max_tokens) makes it.
    # params is request_for(ask(document), with_examples(), max_tokens): the record_study tool, auto, and the two worked examples.
    return {"custom_id": custom_id, "params": request_for(ask(document), with_examples(), max_tokens=max_tokens)}


def run_batch(client, requests: list[dict], log=lambda line: None) -> tuple[dict, float]:
    """Submit, wait for "ended", and return {custom_id: result} and the hours it took."""
    batch = client.messages.batches.create(requests=requests)
    log(f"[1] {batch.id}: {len(requests)} requests submitted{', checking once a minute' if LIVE else ''}")
    while (batch := client.messages.batches.retrieve(batch.id)).processing_status != "ended":
        time.sleep(60)

    # Step 2: Use custom_id fields for correlating batch request/response pairs: store each result under its id.
    #
    #   A batch does not return its results in the order they were sent: in the scripted run the first result is paper-099, the last paper sent. Taking the third result as the third paper's would file one paper's record under another.
    #
    #   Good practice: give every batch request a unique custom_id and match each result by it, never by position, because batch results can come back in any order.
    #   Bad practice: taking the third result as the third document's: results are not in the order they were sent, so one record is filed under another document.
    #
    #   So once the batch has ended, its results are read only by their custom_id, and the hours it took are worked out for the deadline: run_batch(client, requests, log) does it.
    # client.messages.batches.results(batch.id) gives every entry of the ended batch, in whatever order it likes.
    entries = list(client.messages.batches.results(batch.id))
    # The keys are the custom_ids, so a result is found by its paper, never by its place in the list.
    results = {entry.custom_id: entry.result for entry in entries}
    # The batch's own times, created_at to ended_at, give the hours it took, which count against the deadline.
    hours = (batch.ended_at - batch.created_at).total_seconds() / 3600
    log(f"[2] ended after {hours:.1f} h; first result: {entries[0].custom_id}")
    log("    " + ", ".join(f"{n} {kind}" for kind, n in sorted(Counter(r.type for r in results.values()).items())))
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
