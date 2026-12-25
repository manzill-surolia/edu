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

# The requests to send, by custom_id: "CLM-4201" -> its params.
Requests = dict[str, dict]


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


# send_now(): sends each request through the Messages API (full price, an answer in seconds) and returns the results by custom_id.
#   def send_now(...)   makes a function with this name; process() in
#                       routing/day.py calls it as SEND[NOW]
#   client              the connection to the model
#   requests: Requests  input: custom_id -> its params, such as
#                       "CLM-4201" -> for_claim(claim)
#   clock               the clock: RealClock, or the scripted one
#   log                 where the [3] lines go
#   -> dict             returns custom_id -> its result, in the shape
#                       a batch result has
def send_now(client, requests: Requests, clock, log) -> dict:
    # results will hold one result per custom_id; it starts empty.
    results = {}

    # We go through the requests one by one: each custom_id with its params.
    for custom_id, params in requests.items():
        #   Good practice: when sending requests one at a time, catch the API error of each, and record it as that request's result, so one failed call stops none of the others.

        #   Bad practice: letting one SDK exception end the loop: every request after it is never sent, and nothing shows which items were skipped.

        # Step 3:

        # We try the call; an exception jumps to the except below.
        try:
            # client.messages.create(**params) sends the very body a batch request would hold (`**` passes a dict as named arguments) and gives back the reply.
            message = client.messages.create(**params)

            # We wrap the reply in a "succeeded" result, as a batch result has it.
            result = SimpleNamespace(type="succeeded", message=message)
        except Exception as exc:
            # Every API error of the SDK has exc.request; anything else is a mistake in our own code, so we raise it again.
            if not hasattr(exc, "request"):
                raise

            # We take the error's type with getattr(), or "api_error" when it has none.
            #   getattr(exc, "type", None)  the error's type, or None
            #   ... or "api_error"          "api_error" when that is None
            error_type = getattr(exc, "type", None) or "api_error"

            # We take the API's own words with getattr(), or the exception's text when it has none.
            #   getattr(exc, "api_message", None)  its API words, or None
            #   ... or str(exc)                    the exception as text
            error_message = getattr(exc, "api_message", None) or str(exc)

            # We keep both in one error, so this failure stops no other claim.
            error = SimpleNamespace(type=error_type, message=error_message)

            # We wrap it in an "errored" result, with the error one level down (result.error.error), as a batch result has it.
            result = SimpleNamespace(type="errored", error=SimpleNamespace(error=error))

        # We keep the result under its custom_id in results.
        results[custom_id] = result

        # We log when it came back (the clock's time, :%H:%M:%S), its custom_id and its type: "07:00:03  CLM-4201  succeeded".
        log(f"[3] {clock.now():%H:%M:%S}  {custom_id}  {result.type}")

    # We return every result, by custom_id.
    return results


#   Good practice: give each batch request a unique custom_id, and poll about once a minute until processing_status is "ended"; polling faster doesn't make the batch finish sooner.

#   Bad practice: taking "ended" to mean every request worked: an ended batch can still hold errored, expired or canceled requests.

# send_batch(): sends the requests as one batch (half price, an answer within 24 hours); if the API refuses create(), nothing runs or is paid, and the error stops the program.
#   def send_batch(...)  makes a function with this name; process()
#                        in routing/day.py calls it as SEND[BATCH]
#   client               the connection to the model
#   requests: Requests   input: custom_id -> its params, such as
#                        "CLM-4101" -> for_claim(claim)
#   clock                the clock: RealClock, or the scripted one
#   log                  where the [4] and [5] lines go
#   -> dict              returns custom_id -> its result
def send_batch(client, requests: Requests, clock, log) -> dict:
    # Step 4:

    # batch_requests will hold one entry per request, as the batch API wants it; it starts empty.
    batch_requests = []

    # We go through the requests: each custom_id with its params.
    for custom_id, params in requests.items():
        # We add one entry: its custom_id and its params.
        batch_requests.append({"custom_id": custom_id, "params": params})

    # client.messages.batches.create() sends every request at once, in one batch.
    batch = client.messages.batches.create(requests=batch_requests)

    # We log the time, the batch's id and how many requests it holds: "07:00  sent batch-1, 6 requests".
    log(f"[4] {clock.now():%H:%M}  sent {batch.id}, {len(requests)} requests")

    # We ask about the batch again and again, a minute apart, until it has ended (while True goes round until a break).
    while True:
        # We ask client.messages.batches.retrieve(batch.id) for the batch as it is now.
        batch = client.messages.batches.retrieve(batch.id)

        # If its processing_status is "ended", every request is finished, so we leave the loop.
        if batch.processing_status == "ended":
            break

        # If not, we wait a minute with clock.sleep(60); polling faster doesn't make the batch finish sooner.
        clock.sleep(60)

    # We log the time and the batch's status, now "ended".
    log(f"[4] {clock.now():%H:%M}  {batch.processing_status}")

    #   Good practice: match batch results to their inputs by custom_id, never by position, and check each succeeded result for the tool call, since "succeeded" only means the model answered.

    #   Bad practice: pairing results with requests by list order: results can come back in any order, so a record gets saved under the wrong claim.

    # Step 5:

    # client.messages.batches.results(batch.id) gives each request's entry, in any order.
    entries = client.messages.batches.results(batch.id)

    # results will hold each result by its custom_id; it starts empty.
    results = {}

    # We go through the entries as they come.
    for entry in entries:
        # We key the entry's result by its custom_id, never by position.
        results[entry.custom_id] = entry.result

    # We go through the results: result.type separates succeeded from errored, canceled or expired.
    for custom_id, result in results.items():
        # We log each type beside its custom_id: "CLM-4105        expired".
        log(f"[5]   {custom_id:<15} {result.type}")

    # We return every result, by custom_id.
    return results
