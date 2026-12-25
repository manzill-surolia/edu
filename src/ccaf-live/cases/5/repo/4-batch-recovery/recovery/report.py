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


#   Good practice: Report success per real work item, not per request, and list what is still open with its reason, so a missing result is never taken for a finished one.

#   Bad practice: Counting succeeded requests counts chunks and cut-off answers as done, so a pull request with a missing test file looks finished.

# report(): sums up the night per pull request: the numbers, and what is still open with its reason.
#   def report(...)  makes a function with this name; main() in
#                    recovery/run.py and ci/job.py call it
#   night: Night     input: the night, with every try of both batches
#   -> dict          returns the numbers and the open lists, as data:
#                    {"pull_requests": 200, "done": 195, ...}
def report(night: Night) -> dict:
    # Step 8:

    # We call night.numbers(): every pull request that has a result, 200 of them.
    numbers = night.numbers()

    # We call night.next_batch(): the plan of what is still open, for the next batch or for a person.
    plan = night.next_batch()

    # We start an empty list for the pull requests that are done.
    done = []

    # We go through the pull requests one by one.
    for number in numbers:
        # If night.tests(number) gives its files, all of them, the pull request is done: we append its number.
        if night.tests(number):
            done.append(number)

    # We start an empty list for the pull requests done at once, in the first batch.
    at_once = []

    # We go through the pull requests that are done.
    for number in done:
        # We work out the custom_id of the whole file: "pr-1064".
        whole_file = custom_id(number)

        # We get the whole file's tries; get() gives a list with one empty Try() for a file that was never sent whole.
        tries = night.tries.get(whole_file, [Try()])

        # We take the first try ([0]): the one of the first batch.
        first_try = tries[0]

        # If that first try already had a good test file (its code is not ""), the pull request was done at once: we append its number.
        if first_try.code:
            at_once.append(number)

    # We start an empty dict: a pull request's number, as text, leads to the functions that none of its tests calls.
    untested = {}

    # We go through the pull requests that are done: a done one can still have a gap.
    for number in done:
        # We call night.untested(number): the names of its functions that no test calls, [] when every one has a test.
        names = night.untested(number)

        # If there are such functions, we keep their names under the number, as text: "1064".
        if names:
            untested[str(number)] = names

    # We start an empty list for the custom_ids of the next batch.
    next_batch = []

    # We go through the requests of the plan.
    for request in plan.requests:
        # We append the request's custom_id: "pr-1164".
        next_batch.append(request["custom_id"])

    # We start an empty dict: a pull request's number, as text, leads to why it needs a person.
    person = {}

    # We go through plan.person: each pull request's number and why another try won't help (.items() gives the pairs).
    for number, why in plan.person.items():
        # We keep the pull request's title and the reason under its number: "Stop letters in Iceland: invalid request: ...".
        #   night.pulls[number].title  the pull request's title
        #   {why}                      the reason: "invalid request: ..."
        person[str(number)] = f"{night.pulls[number].title}: {why}"

    # We return the counts of pull requests, not of requests, and the open lists, so a missing result is never taken for a finished one.
    #   len(numbers)  every pull request with a result: 200
    #   len(done)     those with all their tests: 195
    #   len(at_once)  those done in the first batch: 180
    return {"pull_requests": len(numbers), "done": len(done), "done_at_once": len(at_once),
            "untested": untested,
            "next_batch": next_batch,
            "person": person}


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
