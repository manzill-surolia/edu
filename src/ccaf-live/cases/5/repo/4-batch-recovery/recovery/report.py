"""
What the night ends with: which pull requests have tests, what is open.

  report(night)  the numbers and the open list, as data;
                 ci/job.py saves it beside the tests
  lines(done)    the same for a person to read
"""

from __future__ import annotations

from recovery.causes import Try
from recovery.night import Night
from recovery.request import custom_id


def report(night: Night) -> dict:
    # Step 8: Count the Final Success Rate in pull requests, not requests, and list what is still open.
    #
    #   A chunk alone is of no use to anybody: what counts is how many pull requests have all their tests, in the pretend run 195 of 200, 180 at once and 15 by the retry. The other five stay on the list with their reason, the next batch for pr-1164 and a chunk that was cut off, a person for three invalid requests, so nobody takes a missing test file for a finished one.
    #
    #   Good practice: Report success per real work item, not per request, and list what is still open with its reason, so a missing result is never taken for a finished one.
    #   Bad practice: Counting succeeded requests counts chunks and cut-off answers as done, so a pull request with a missing test file looks finished.
    #
    #   So the night ends with the numbers and the open list as data, which ci/job.py saves in batch-metadata/night.json, made by report(night).
    # night.next_batch() says what is still open: requests worth sending, and the pull requests that need a person.
    numbers, plan = night.numbers(), night.next_batch()
    # A pull request is done when tests(number) gives its files, all of them.
    done = [number for number in numbers if night.tests(number)]
    # Done at once: the first try of the whole file already had a good test file.
    at_once = [number for number in done if night.tries.get(custom_id(number), [Try()])[0].code]
    # untested(number) names the functions that no test calls, so a done pull request can still show a gap.
    return {"pull_requests": len(numbers), "done": len(done), "done_at_once": len(at_once),
            "untested": {str(number): names for number in done if (names := night.untested(number))},
            "next_batch": [request["custom_id"] for request in plan.requests],
            "person": {str(number): f"{night.pulls[number].title}: {why}" for number, why in plan.person.items()}}


def lines(end: dict) -> list[str]:
    again = end["done"] - end["done_at_once"]
    out = [f"tests for {end['done']} of {end['pull_requests']} pull requests: {end['done_at_once']} at once, {again} by the retry"]
    if end["untested"]:
        out.append("    done, but with functions that no test calls: "
                   + ", ".join(f"{number} ({len(names)})" for number, names in end["untested"].items()))
    if end["next_batch"]:
        out.append("    open, for the next batch: " + ", ".join(end["next_batch"]))
    if end["person"]:
        out.append("    open, for a person:")
        out += [f"      {number} {why}" for number, why in end["person"].items()]
    return out
