"""
C6.4 · Two ways to send the same requests: one by one now, or all together in a batch

Both take {custom_id: request} and return {custom_id: result}, in the shape a batch result has. So the code after them
doesn't need to know which way a request went.
"""

from __future__ import annotations

import re
import time
from collections import Counter
from datetime import datetime
from types import SimpleNamespace

CLAIM_ID = re.compile(r"[A-Za-z0-9_-]{1,50}")  # a custom_id takes these characters, up to 64. The rest is for "-part12"
PART = "-part"  # CLM-4103-part2: the custom_id of a part, made in recovery/next_step.py


class RealClock:
    """The computer's clock. The scripted run has its own, so that a batch doesn't take real time."""
    now = staticmethod(lambda: datetime.now().astimezone())
    sleep = staticmethod(time.sleep)


def check_ids(claim_ids: list[str]) -> None:
    """Before anything is sent: one bad or doubled custom_id, and the API refuses the whole batch."""
    bad = [i for i in claim_ids if not isinstance(i, str) or not CLAIM_ID.fullmatch(i) or PART in i]
    twice = [i for i, times in Counter(claim_ids).items() if times > 1]
    if bad or twice:
        raise ValueError(f"these claim ids can't be a custom_id: {', '.join(map(repr, bad + twice))}. Nothing was sent.")


def send_now(client, requests: dict[str, dict], clock, log) -> dict:
    """The Messages API: full price, an answer in seconds."""
    results = {}
    for custom_id, params in requests.items():
        # Step 3: A person waits, so this claim goes now, by itself. The SDK raises an error where a batch returns an
        # "errored" result. Here it becomes the same kind of result, so one failed claim doesn't stop the others.
        try:
            result = SimpleNamespace(type="succeeded", message=client.messages.create(**params))
        except Exception as exc:
            if not hasattr(exc, "request"):  # every API error of the SDK has it. Anything else is a mistake in our code
                raise
            error = SimpleNamespace(type=getattr(exc, "type", None) or "api_error", message=getattr(exc, "api_message", None) or str(exc))
            result = SimpleNamespace(type="errored", error=SimpleNamespace(error=error))
        results[custom_id] = result
        log(f"[3] {clock.now():%H:%M:%S}  {custom_id}  {result.type}")
    return results


def send_batch(client, requests: dict[str, dict], clock, log) -> dict:
    """The Message Batches API: half the price, an answer within 24 hours. If the API refuses create(), no request runs and
    nothing is paid. The error stops the program."""
    # Step 4: One request per claim, each with its custom_id. Then ask once a minute until the batch has "ended". That says
    # every request is finished, not that every one worked. Asking more often doesn't make a batch faster.
    batch = client.messages.batches.create(requests=[{"custom_id": i, "params": p} for i, p in requests.items()])
    log(f"[4] {clock.now():%H:%M}  sent {batch.id}, {len(requests)} requests")
    while (batch := client.messages.batches.retrieve(batch.id)).processing_status != "ended":
        clock.sleep(60)
    log(f"[4] {clock.now():%H:%M}  {batch.processing_status}")

    # Step 5: Results come back in any order. custom_id says which claim each one belongs to; its place in the list says
    # nothing. "succeeded" means that Claude answered, not that there is a record.
    results = {entry.custom_id: entry.result for entry in client.messages.batches.results(batch.id)}
    for custom_id, result in results.items():
        log(f"[5]   {custom_id:<15} {result.type}")
    return results
