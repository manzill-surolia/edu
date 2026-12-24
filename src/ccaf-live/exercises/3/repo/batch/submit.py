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

def build(custom_id: str, document: str, max_tokens: int = 16000) -> dict:
    # Step 1:

    return {"custom_id": custom_id, "params": request_for(ask(document), with_examples(), max_tokens=max_tokens)}


def run_batch(client, requests: list[dict], log=lambda line: None) -> tuple[dict, float]:
    """Submit, wait for "ended", and return {custom_id: result} and the hours it took."""
    batch = client.messages.batches.create(requests=requests)
    log(f"[1] {batch.id}: {len(requests)} requests submitted{', checking once a minute' if LIVE else ''}")
    while (batch := client.messages.batches.retrieve(batch.id)).processing_status != "ended":
        time.sleep(60)

    #   Good practice: give every batch request a unique custom_id and match each result by it, never by position, because batch results can come back in any order.

    #   Bad practice: taking the third result as the third document's: results are not in the order they were sent, so one record is filed under another document.

    # Step 2:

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
