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


def send_now(client, requests: dict[str, dict], clock, log) -> dict:
    """The Messages API: full price, an answer in seconds."""
    results = {}
    for custom_id, params in requests.items():
        # Step 3: Send now what is not suitable for a batch: blocking workflows that humans wait for, one claim at a time.
        #
        #   A reviewer starts on a same-day claim as soon as its extraction is ready, so it goes through the Messages API and is back in seconds, at the full price; when one call fails the SDK raises an error, and that must not stop the other claims.
        #
        #   Good practice: when sending requests one at a time, catch the API error of each, and record it as that request's result, so one failed call stops none of the others.
        #   Bad practice: letting one SDK exception end the loop: every request after it is never sent, and nothing shows which items were skipped.
        #
        #   So each request is sent by itself, and a failure becomes the same "errored" result a batch would give: send_now(client, requests, clock, log) returns {custom_id: result}.
        try:
            # client.messages.create(**params) sends the very body a batch request would hold; its reply becomes a "succeeded" result.
            result = SimpleNamespace(type="succeeded", message=client.messages.create(**params))
        except Exception as exc:
            # Every API error of the SDK has exc.request; anything else is a mistake in our own code, so it is raised.
            if not hasattr(exc, "request"):
                raise
            # The error's type and message go into an "errored" result shaped like a batch's, so one failure stops no other claim.
            error = SimpleNamespace(type=getattr(exc, "type", None) or "api_error", message=getattr(exc, "api_message", None) or str(exc))
            result = SimpleNamespace(type="errored", error=SimpleNamespace(error=error))
        # The result is kept under its custom_id, and the log shows when it came back.
        results[custom_id] = result
        log(f"[3] {clock.now():%H:%M:%S}  {custom_id}  {result.type}")
    return results


def send_batch(client, requests: dict[str, dict], clock, log) -> dict:
    """The Message Batches API: half the price, an answer within 24 hours. If the API refuses create(), no request runs and
    nothing is paid. The error stops the program."""
    # Step 4: Submit batch with custom_id for each claim, then poll until the batch has ended.
    #
    #   The six backlog claims go out together, and their results can come back in any order, so each request carries its claim id as custom_id; "ended" means every request is finished, not that each one worked.
    #
    #   Good practice: give each batch request a unique custom_id, and poll about once a minute until processing_status is "ended"; polling faster doesn't make the batch finish sooner.
    #   Bad practice: taking "ended" to mean every request worked: an ended batch can still hold errored, expired or canceled requests.
    #
    #   So the batch is created once and asked about once a minute, since asking more often doesn't make it faster: send_batch(client, requests, clock, log) waits with clock.sleep(60).
    # client.messages.batches.create(requests=...) takes one custom_id and params per claim: the same body the Messages API gets.
    batch = client.messages.batches.create(requests=[{"custom_id": i, "params": p} for i, p in requests.items()])
    log(f"[4] {clock.now():%H:%M}  sent {batch.id}, {len(requests)} requests")
    # client.messages.batches.retrieve(batch.id) is asked again until its processing_status is "ended".
    while (batch := client.messages.batches.retrieve(batch.id)).processing_status != "ended":
        clock.sleep(60)
    log(f"[4] {clock.now():%H:%M}  {batch.processing_status}")

    # Step 5: On completion, separate succeeded/failed results, each matched to its claim by custom_id.
    #
    #   Results come back in any order, in the scripted run even the reverse of the order sent, so a place in the list says nothing; and "succeeded" only means Claude answered: CLM-4106 succeeded with no tool call in its reply.
    #
    #   Good practice: match batch results to their inputs by custom_id, never by position, and check each succeeded result for the tool call, since "succeeded" only means Claude answered.
    #   Bad practice: pairing results with requests by list order: results can come back in any order, so a record gets saved under the wrong claim.
    #
    #   So every result is filed under its custom_id, and read_result(result) later says whether it holds a record: send_batch(client, requests, clock, log) returns {custom_id: result}.
    # client.messages.batches.results(batch.id) yields each entry with its custom_id; the dict files the results by custom_id, not by place.
    results = {entry.custom_id: entry.result for entry in client.messages.batches.results(batch.id)}
    # result.type separates succeeded from errored, canceled or expired; the log shows each one beside its custom_id.
    for custom_id, result in results.items():
        log(f"[5]   {custom_id:<15} {result.type}")
    return results
