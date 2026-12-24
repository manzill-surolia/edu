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
    # Step 8: Count finished pull requests, not requests, and list what's open.
    #   Why: a chunk alone is of no use to anybody.
    #   - What is open stays on the list with its reason,
    #     so nobody takes a missing test file for a finished one.
    numbers, plan = night.numbers(), night.next_batch()
    done = [number for number in numbers if night.tests(number)]
    at_once = [number for number in done if night.tries.get(custom_id(number), [Try()])[0].code]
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
