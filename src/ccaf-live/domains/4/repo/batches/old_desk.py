"""
The desk before: one batch for all, results by position, all again.

Sends the same request bodies as the new desk: only the rest differs.
  - The API wants a custom_id, and gets one: a number nobody reads.
  - No real work goes through this desk.
  - Even with --live it runs on the stand-in of demo/,
    because it would pay for the same answers twice.
"""

from __future__ import annotations

from typing import NamedTuple

from batches.pages import document_request
from batches.send import run_batch
from criteria.request import REPORT, findings_schema, for_claude, parts, review_request
from extraction.request import read_call


class Everything(NamedTuple):
    names: list[str]  # what was sent, in this order
    batch: object
    came: list  # the results of the first batch, in the order in which they came
    again: list  # and of the second one


def send_everything(client, pr: str, documents: list[str]) -> Everything:
    """The review and the documents, in one batch at half the price. If anything failed, the whole batch goes out again."""
    rules = for_claude()
    bodies = [review_request(pr, rules, findings_schema(list(parts(rules)[REPORT]))), *map(document_request, documents)]
    requests = {f"request-{n}": params for n, params in enumerate(bodies, 1)}
    batch, came = run_batch(client, requests, sleep=lambda seconds: None)
    failed = any(entry.result.type != "succeeded" for entry in came)
    again = run_batch(client, requests, sleep=lambda seconds: None)[1] if failed else []
    return Everything([pr, *documents], batch, came, again)


#   Good practice: match every batch result to its request by custom_id, never by position, because a batch returns results in any order.

#   Bad practice: pairing results with requests in the order they came, as by_position does: records end up on the wrong documents, and no error warns you.

# by_position(): gives each name the result that came at its place. WRONG: results come back in any order.
#   def by_position(...)  makes a function with this name
#   names: list[str]      input: what was sent, in the order it was sent
#   came: list            input: the results, in the order they came
#   -> dict[str, object]  returns each name -> the result at its place
def by_position(names: list[str], came: list) -> dict[str, object]:
    # Step 1:

    # We pair the first name with the first result, the second with the second, and so on, and return the pairs as a dict.
    #   zip(names, came)        pairs them by place: ("PR-61", first result)
    #   for name, entry in ...  takes each pair apart into two names
    #   {name: entry for ...}   a short for loop that makes a dict:
    #                           name -> the result that got its place
    return {name: entry for name, entry in zip(names, came)}


def in_place(old: Everything) -> list[str]:
    """The names that got their own result."""
    got = by_position(old.names, old.came)
    return [name for n, name in enumerate(old.names, 1) if got[name].custom_id == f"request-{n}"]


def swapped(old: Everything) -> tuple[str, dict]:
    """(a document, the record of another one that it got)"""
    got, right = by_position(old.names, old.came), in_place(old)
    for name in (name for name in old.names[1:] if name not in right and got[name].result.type == "succeeded"):
        if call := read_call(got[name].result.message)[0]:
            return name, call.input
    raise LookupError("every document got its own record")


def paid_twice(old: Everything) -> int:
    """Requests that worked in both batches. One that failed is not billed."""
    worked = [{entry.custom_id for entry in entries if entry.result.type == "succeeded"} for entries in (old.came, old.again)]
    return len(worked[0] & worked[1])


def failed_twice(old: Everything) -> list[str]:
    failed = [{entry.custom_id for entry in entries if entry.result.type != "succeeded"} for entries in (old.came, old.again)]
    return [name for n, name in enumerate(old.names, 1) if f"request-{n}" in failed[0] & failed[1]]
