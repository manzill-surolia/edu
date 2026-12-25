"""
The calls to the API: the first batch, waiting for it, counting tokens.

  first_batch(pulls)  the night's requests, one for each pull request
  wait(client, id)    returns the batch when it has ended
  counts(batch)       how many of its requests ended in which way
  counter(client)     a function that counts a request's input tokens
"""

from __future__ import annotations

import time
from collections.abc import Callable

from pull_requests.backlog import Pull
from recovery.request import custom_id, request_for


#   Good practice: Give every batch request a custom_id that leads back to its source item: batch results come back in any order, matched only by that id.

#   Bad practice: A custom_id like req-17 needs a lookup table to find its pull request; lose it, and a failure hours later can't be traced back.

# first_batch(): builds the night's requests, one for each pull request.
#   def first_batch(...)  makes a function with this name; main() in
#                         recovery/run.py calls it
#   pulls: list[Pull]     input: the night's pull requests, 200 of them,
#                         from 1001 to 1200
#   -> list[dict]         returns the requests: one dict for each pull
#                         request, {"custom_id": "pr-1001", "params": ...}
def first_batch(pulls: list[Pull]) -> list[dict]:
    # Step 1:

    # We return one request for each pull request, with a custom_id that leads back to it (the brackets are a short for loop).
    #   [{...} for pull in pulls]  a new list, one dict for each pull
    #   custom_id(pull.number)     its id, made from the number: "pr-1064"
    #   request_for(pull, ...)     the request itself: model, max_tokens,
    #                              the task and the file
    #   pull.source                the whole file of the pull request
    return [{"custom_id": custom_id(pull.number), "params": request_for(pull, pull.source)} for pull in pulls]


def wait(client, batch_id: str, minutes: int = 25 * 60, sleep=time.sleep):
    """Most batches end within an hour, the limit is 24 hours. There is nothing to stream, so look again every minute."""
    for _ in range(minutes):
        if (batch := client.messages.batches.retrieve(batch_id)).processing_status == "ended":
            return batch
        sleep(60)
    raise TimeoutError(f"{batch_id} has not ended after {minutes} minutes. It goes on by itself: wait for the same id again.")


def counts(batch) -> str:
    """The batch's own numbers. An answer that was cut off is among the succeeded ones here."""
    kinds = ("succeeded", "errored", "expired", "canceled")
    return ", ".join(f"{n} {kind}" for kind in kinds if (n := getattr(batch.request_counts, kind)))


def counter(client) -> Callable[[dict], int | None]:
    """Counting is free. None means that the API won't even count this request: there is a mistake in it (400), or it is
    larger than any request may be (413). Both are for a person."""
    def count(params: dict) -> int | None:
        try:
            return client.messages.count_tokens(**{k: v for k, v in params.items() if k != "max_tokens"}).input_tokens
        except Exception as error:  # an APIStatusError of the SDK; its package isn't here without --live
            if getattr(error, "status_code", None) not in (400, 413):
                raise
            return None
    return count
