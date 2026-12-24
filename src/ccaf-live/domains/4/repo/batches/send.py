"""
Two ways to send: a batch, and an ordinary call.

Both take {custom_id: request} and give {custom_id: result}.
  - The results look as a batch has them, either way.
  - So whatever reads them needn't know which way a request went.
  - The body of a request is the same in both.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from datetime import timedelta
from types import SimpleNamespace
from typing import NamedTuple

from backend import store
from batches.plan import BATCH, in_words
from criteria.request import NotReviewed
from criteria.review_desk import review

CUSTOM_ID = re.compile(r"[a-zA-Z0-9_-]{1,64}")  # what the API takes. One bad id, and it refuses the whole batch
LOOK_EVERY = 60  # seconds. Looking more often doesn't make a batch faster
ONE_TRY = 140  # seconds. With one more try the review has an answer, or an error, in less than five minutes
LONG_CALL = 1800  # seconds. Without a limit of its own the SDK refuses a call with a large max_tokens


class Sent(NamedTuple):
    results: dict[str, object]  # custom_id -> its result
    took: timedelta
    said: str  # for the log


#   Good practice: run a check that blocks people as a normal call with a time limit, and treat no answer as "not reviewed", never as "nothing found".

#   Bad practice: putting a check people wait on in a batch to save half the price, or posting an empty review when the call fails: they wait a day, or merge unchecked.

# We define review_now(): it returns True when the review is done and its comments are posted, False when there is no review, whatever an earlier one said (-> bool).
def review_now(client, pr: str) -> bool:
    # Step 3:

    # We try the review as an ordinary call; an error inside it jumps to the except lines below.
    try:
        # client.with_options(timeout=ONE_TRY, max_retries=1) gives review(client, pr) 140 seconds and one more try; store.post() posts its findings.
        store.post(pr, review(client.with_options(timeout=ONE_TRY, max_retries=1), pr))

        # The review is posted, so we return True.
        return True

    # A review that broke off (NotReviewed) goes to a person with store.hand_over(pr, reason), and nothing is posted.
    except NotReviewed as why:
        store.hand_over(pr, f"not reviewed: {why}")

    # An API error goes to a person too, named by api_error(); an error that didn't come from the API is raised again there.
    except Exception as error:
        store.hand_over(pr, f"not reviewed: {api_error(error)}")

    # No review was posted, so we return False.
    return False


def check_names(documents: list[str]) -> None:
    """Before anything is sent: every name can be a custom_id, now and with "-page12" behind it, and none looks like a page."""
    fits = lambda name: CUSTOM_ID.fullmatch(name) and CUSTOM_ID.fullmatch(f"{name}-page999") and not re.search(r"-page\d+$", name)
    bad = [d for d in documents if not isinstance(d, str) or not fits(d)]
    if bad:
        raise ValueError(f"these names can't be a custom_id: {', '.join(map(repr, bad))}. Nothing was sent.")


#   Good practice: name each batch request after its document in custom_id, so every result says whose it is when it comes back.

#   Bad practice: numbers like request-3 as custom_id: the result is tied to a request, but nothing says which document it was, so a mix-up is hard to find.

# We define run_batch(): it sends one batch, waits for its end, and returns it with its results in the order they came (-> tuple).
def run_batch(client, requests: dict[str, dict], sleep: Callable[[float], None], log=lambda line: None) -> tuple[object, list]:
    # Step 4:

    # client.messages.batches.create() sends every request with its custom_id, named after its document, and its params (the brackets are a short for loop).
    batch = client.messages.batches.create(requests=[{"custom_id": i, "params": params} for i, params in requests.items()])

    # The batch's id is logged: if this program stops, the batch goes on, and its results can still be read.
    log(f"{batch.id}, {len(requests)} requests")

    # We fetch the batch with retrieve() (`:=` keeps it in `batch`) until it is "ended" (all finished, not all worked), and sleep(LOOK_EVERY) waits 60 seconds between looks.
    while (batch := client.messages.batches.retrieve(batch.id)).processing_status != "ended":
        sleep(LOOK_EVERY)

    # We return the batch and its results from client.messages.batches.results(), made into a list.
    return batch, list(client.messages.batches.results(batch.id))


def send(client, requests: dict[str, dict], go: str, sleep, log) -> Sent:
    """All of these requests, the way that the plan says."""
    if go != BATCH:
        log(f"{len(requests)} ordinary calls")
        return send_now(client, requests)
    batch, entries = run_batch(client, requests, sleep, log)
    took = batch.ended_at - batch.created_at
    kinds = Counter(entry.result.type for entry in entries)
    said = f"ended after {in_words(took)}: {', '.join(f'{n} {kind}' for kind, n in kinds.items())}"
    return Sent({entry.custom_id: entry.result for entry in entries}, took, said)


def send_now(client, requests: dict[str, dict]) -> Sent:
    """One after the other, at the full price. An error becomes a result, as in a batch, so it doesn't stop the others."""
    patient, results = client.with_options(timeout=LONG_CALL), {}
    for custom_id, params in requests.items():
        try:
            results[custom_id] = SimpleNamespace(type="succeeded", message=patient.messages.create(**params))
        except Exception as error:
            results[custom_id] = SimpleNamespace(type="errored", error=SimpleNamespace(
                error=SimpleNamespace(type=api_error(error), message=str(error))))
    return Sent(results, timedelta(0), f"done: {len(results)} answers")


def api_error(error: Exception) -> str:
    """The API's name for an error of a call. Anything that didn't come from the API is a mistake in our code: it goes on."""
    if not hasattr(error, "request"):  # every APIError of the SDK has it, and the SDK isn't there without --live
        raise error
    return getattr(error, "type", None) or "no_answer"  # the time limit or the network: there is no reply with a type in it
