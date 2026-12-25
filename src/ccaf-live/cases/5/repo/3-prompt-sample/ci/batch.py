"""
The batch of 200: build it, send it after the sample passed, collect it.

  python -m ci.batch sample --live
      one round on the five, with .claude/CLAUDE.md as it is now
  python -m ci.batch submit --live
      the same round; if it passes, send the batch and print its id
  python -m ci.batch submit 1041 --live
      the same, but only for the pull requests named here
  python -m ci.batch collect <id> --live
      check every result, save the good test files in generated/

The jobs in .github/workflows/ run these commands.
  - The exit code is 1 when the sample doesn't pass.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from checks.generated import Problem, problems
from pull_requests.backlog import Pull, backlog
from refine.request import read_code, request_for
from refine.sample import enough, good, pick, show, try_sample
from refine.standards import standards

GENERATED = Path(__file__).resolve().parents[1] / "generated"

# The problems the checks found in one pull request's test file.
Problems = list[Problem]

# One sample round: each pull request's number -> the problems of its test file.
Round = dict[int, Problems]


#   Good practice: Send the batch with the exact prompt text that passed the sample, and a custom_id of its own on each request, as results come back in any order.

#   Bad practice: Editing the standards between the sample and the batch: the batch then sends a prompt nobody tested, and the sample's result says nothing about it.

# batch_requests(): builds the batch, one request per pull request, each with a custom_id of its own.
#   def batch_requests(...)  makes a function with this name; submit()
#                            here and main() in refine/loop.py run it
#   pulls: list[Pull]        input: the pull requests, 1001 to 1200
#   text: str                input: the standards that passed the sample
#   -> list[dict]            returns the requests, "pr-1001" to "pr-1200"
def batch_requests(pulls: list[Pull], text: str) -> list[dict]:
    # Step 7:

    # We return one request per pull request: the custom_id "pr-" and its number, and as params the same request_for(pull, text) that the sample sent (the brackets are a short for loop).
    #   [{...} for pull in pulls]  one dict for each pull request, in order
    #   f"pr-{pull.number}"        the custom_id: "pr-1001"
    #   request_for(pull, text)    the request: model, system prompt, diff
    return [{"custom_id": f"pr-{pull.number}", "params": request_for(pull, text)} for pull in pulls]


#   Good practice: Refine a prompt on a few direct requests before sending a big batch: a gap in the prompt is repeated in every request of the batch.

#   Bad practice: Iterating on the full batch pays for all 200 requests each round and can wait up to 24 hours per round for the results.

# cost(): compares, as text, the cost of refining on the sample with the cost of refining on full batches.
#   def cost(...)        makes a function with this name; main() in
#                        refine/loop.py runs it
#   rounds: list[Round]  input: what the checks found, a dict per round
#   everything: int      input: how many pull requests the batch has, 200
#   -> str               returns the comparison, four lines of text
def cost(rounds: list[Round], everything: int) -> str:
    # Step 8:

    # direct_costs starts as an empty list: what each sample round costs.
    direct_costs = []

    # We go through the sample rounds, and each one costs 2 per direct request: 5 requests cost 10.
    for found in rounds:
        direct_costs.append(len(found) * 2)

    # direct is what all the sample rounds cost together (sum() adds them up): 30.
    direct = sum(direct_costs)

    # batches starts as an empty list: the size of each batch, had every round been a batch.
    batches = []

    # left starts as every pull request: the first batch would hold them all.
    left = everything

    # We go through the sample rounds in order.
    for found in rounds:
        # Without a sample, this round would be a batch of everything that is left, so we append left to batches; when left is 0 there is no batch.
        if left:
            batches.append(left)

        # The share that failed on the sample (all minus good()) is the share that would go into the next batch (`//` divides and drops the rest).
        left = left * (len(found) - good(found)) // len(found)

    # We return the text that compares both sums, at 1 per batch request.
    #   (f"..." f"...")    four f-strings in brackets make one text
    #   len(rounds[0])     how many pull requests a round has: 5
    #   map(str, batches)  each batch size as text: "200", "200", "80"
    #   ' + '.join(...)    them with " + " between: "200 + 200 + 80"
    #   sum(batches)       what all those batches cost: 480
    return (f"a batch request costs 1, a direct request 2\n"
            f"    {len(rounds)} x {len(rounds[0])} direct, then the batch: {direct} + {everything} = {direct + everything}\n"
            f"    the same rounds on all {everything}: {' + '.join(map(str, batches))} = {sum(batches)}\n"
            f"    and each batch can take up to 24 hours")


def submit(client, pulls: list[Pull], text: str, only: list[int], log=print) -> str | None:
    """Try the sample, then send. Returns the batch's id, or None when the sample didn't pass. Both get the same
    `text`, so nobody can change the standards between the two."""
    if unknown := sorted(set(only) - {pull.number for pull in pulls}):
        raise SystemExit(f"No such pull request: {unknown}")
    found = try_sample(client, pick(pulls), text)
    show(found, log)
    if not enough(found):
        return None
    chosen = [pull for pull in pulls if not only or pull.number in only]
    return client.messages.batches.create(requests=batch_requests(chosen, text)).id


def answer(result) -> tuple[str, str]:
    """(the test file, "") or ("", why there is none). "succeeded" only says that the request ran."""
    if result.type == "succeeded":
        return read_code(result.message)
    return "", f"errored: {result.error.error.message}" if result.type == "errored" else result.type


def collect(client, batch_id: str, pulls: list[Pull]) -> tuple[dict[int, str], dict[int, str]]:
    """({pull request: its test file}, {pull request: what is wrong}). Every file goes through the checks of the sample."""
    by_id, files, wrong = {f"pr-{pull.number}": pull for pull in pulls}, {}, {}
    for entry in client.messages.batches.results(batch_id):
        if not (pull := by_id.get(entry.custom_id)):
            raise SystemExit(f"This batch is not from here: nobody knows {entry.custom_id}.")
        code, why = answer(entry.result)
        if found := [problem.text for problem in problems(pull, code)] if code else [why]:
            wrong[pull.number] = "; ".join(found)
        else:
            files[pull.number] = code
    return files, wrong


def main() -> None:
    from claude_env import LIVE, get_client

    command, *rest = [word for word in sys.argv[1:] if word != "--live"] or ["help"]
    known = (command == "sample" and not rest or command == "submit" and all(word.isdigit() for word in rest)
             or command == "collect" and len(rest) == 1)
    if not known:
        sys.exit(__doc__)
    if not LIVE:  # a job that forgets --live must not report scripted tests as real ones
        sys.exit("These commands call real Claude: add --live. To see the rounds without a key: python -m refine.loop")
    client, pulls = get_client([]), backlog()
    os.environ.pop("ANTHROPIC_API_KEY", None)  # the client has it now; the tests that Claude writes must not

    if command == "sample":
        found = try_sample(client, pick(pulls), standards())
        show(found, print)
        sys.exit(0 if enough(found) else 1)
    if command == "submit":
        batch_id = submit(client, pulls, standards(), [int(word) for word in rest])
        if batch_id is None:
            sys.exit("Nothing sent: the sample didn't pass.")
        print(f"sent: {batch_id}")
        return
    if (state := client.messages.batches.retrieve(rest[0]).processing_status) != "ended":
        sys.exit(f"Not ready: {state}. Most batches end within an hour, the limit is 24 hours.")
    files, wrong = collect(client, rest[0], pulls)
    GENERATED.mkdir(exist_ok=True)
    for number, code in files.items():
        (GENERATED / f"test_pr_{number}.py").write_text(code, encoding="utf-8")
    for number, why in wrong.items():
        print(f"{number}: {why}")
    print(f"{len(files)} test files in generated/, {len(wrong)} pull requests without one")


if __name__ == "__main__":
    main()
