"""
Two ways to send the same requests: one by one now, or in a batch.

Both take {custom_id: request} and return {custom_id: result}.
  - The result has the shape a batch result has.
  - So the code after them doesn't need to know which way it went.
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


# We define send_now(): it sends each request through the Messages API (full price, an answer in seconds) and returns the results by custom_id.
def send_now(client, requests: dict[str, dict], clock, log) -> dict:
    # results will hold one result per custom_id; it starts empty.
    results = {}

    # We go through the requests one by one: each custom_id with its params.
    for custom_id, params in requests.items():
        #   Good practice: when sending requests one at a time, catch the API error of each, and record it as that request's result, so one failed call stops none of the others.

        #   Bad practice: letting one SDK exception end the loop: every request after it is never sent, and nothing shows which items were skipped.

        # Step 3:

        # We try the call; an exception jumps to the except below.
        try:
            # client.messages.create(**params) sends the very body a batch request would hold (`**` passes a dict as named arguments); its reply becomes a "succeeded" result.
            result = SimpleNamespace(type="succeeded", message=client.messages.create(**params))
        except Exception as exc:
            # Every API error of the SDK has exc.request; anything else is a mistake in our own code, so it is raised.
            if not hasattr(exc, "request"):
                raise

            # getattr() takes the error's type (or "api_error") and its message (or the exception's text), so one failure stops no other claim.
            error = SimpleNamespace(type=getattr(exc, "type", None) or "api_error", message=getattr(exc, "api_message", None) or str(exc))

            # We wrap it in an "errored" result, with the error one level down (result.error.error), as a batch result has it.
            result = SimpleNamespace(type="errored", error=SimpleNamespace(error=error))

        # The result is kept under its custom_id in results.
        results[custom_id] = result

        # The log shows when it came back (the clock's time), its custom_id and its type.
        log(f"[3] {clock.now():%H:%M:%S}  {custom_id}  {result.type}")

    # We return every result, by custom_id.
    return results


#   Good practice: give each batch request a unique custom_id, and poll about once a minute until processing_status is "ended"; polling faster doesn't make the batch finish sooner.

#   Bad practice: taking "ended" to mean every request worked: an ended batch can still hold errored, expired or canceled requests.

# We define send_batch(): it sends the requests as one batch (half the price, an answer within 24 hours); if the API refuses create(), nothing runs or is paid, and the error stops the program.
def send_batch(client, requests: dict[str, dict], clock, log) -> dict:
    # Step 4:

    # client.messages.batches.create() sends every request at once, each as a custom_id with its params (the brackets are a short for loop).
    batch = client.messages.batches.create(requests=[{"custom_id": i, "params": p} for i, p in requests.items()])

    # We log the time, the batch's id and how many requests it holds.
    log(f"[4] {clock.now():%H:%M}  sent {batch.id}, {len(requests)} requests")

    # client.messages.batches.retrieve(batch.id) is asked again, a minute apart (clock.sleep(60)), until its processing_status is "ended".
    while (batch := client.messages.batches.retrieve(batch.id)).processing_status != "ended":
        clock.sleep(60)

    # We log the time and the batch's status, now "ended".
    log(f"[4] {clock.now():%H:%M}  {batch.processing_status}")

    #   Good practice: match batch results to their inputs by custom_id, never by position, and check each succeeded result for the tool call, since "succeeded" only means the model answered.

    #   Bad practice: pairing results with requests by list order: results can come back in any order, so a record gets saved under the wrong claim.

    # Step 5:

    # client.messages.batches.results(batch.id) gives each request's entry; we key its result by its custom_id, never by position (the braces are a short for loop that builds a dict).
    results = {entry.custom_id: entry.result for entry in client.messages.batches.results(batch.id)}

    # result.type separates succeeded from errored, canceled or expired; the log shows each one beside its custom_id.
    for custom_id, result in results.items():
        log(f"[5]   {custom_id:<15} {result.type}")

    # We return every result, by custom_id.
    return results
