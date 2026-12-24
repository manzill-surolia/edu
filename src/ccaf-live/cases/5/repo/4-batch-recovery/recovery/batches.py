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

# We define first_batch(): it builds the night's requests, one for each pull request, as a list (-> list[dict]).
def first_batch(pulls: list[Pull]) -> list[dict]:
    # Step 1:

    # Each request gets custom_id(number), e.g. "pr-1064", which leads back to its pull request, and as params request_for() with the whole file (the brackets are a short for loop).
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
