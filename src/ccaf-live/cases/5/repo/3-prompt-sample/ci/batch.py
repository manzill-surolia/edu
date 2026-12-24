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


def batch_requests(pulls: list[Pull], text: str) -> list[dict]:
    # Step 7: Build one request per pull request, with custom_id fields for correlating batch request/response pairs.
    #
    #   A batch returns its 200 results in any order, so a result must say which pull request it belongs to: "pr-1053" leads back to pull request 1053. Each request carries the refined CLAUDE.md testing standards exactly as they passed on the sample, and nothing changes them between the sample and the batch.
    #
    #   Good practice: Send the batch with the exact prompt text that passed the sample, and a custom_id of its own on each request, as results come back in any order.
    #   Bad practice: Editing the standards between the sample and the batch: the batch then sends a prompt nobody tested, and the sample's result says nothing about it.
    #
    #   So each pull request gets a request from request_for(pull, standards), the text that passed, and a custom_id of its own, in batch_requests(pulls, text).
    # Each custom_id is different because each pull request has its own number; collect() finds the pull request by it.
    return [{"custom_id": f"pr-{pull.number}", "params": request_for(pull, text)} for pull in pulls]


def cost(rounds: list[dict[int, list[Problem]]], everything: int) -> str:
    # Step 8: Show how the sample helps maximize first-pass success rates and reduce iterative resubmission costs.
    #
    #   The rounds on the sample are direct requests, which cost twice as much as batch requests, so the sample is not free. But a gap in the prompt is in every request: without the sample, each round would be a batch, first of all 200 and then of every pull request that failed, and each batch can take up to 24 hours.
    #
    #   Good practice: Refine a prompt on a few direct requests before sending a big batch: a gap in the prompt is repeated in every request of the batch.
    #   Bad practice: Iterating on the full batch pays for all 200 requests each round and can wait up to 24 hours per round for the results.
    #
    #   So code compares both ways for the same rounds: each round on five at the direct price and then one batch, or each round on all, in cost(rounds, everything).
    # The rounds on the sample cost 2 per request; without a sample, the first batch would hold every pull request.
    direct, batches, left = sum(len(found) * 2 for found in rounds), [], everything
    for found in rounds:
        # Without a sample, this round would be a batch of everything that is left.
        batches += [left] if left else []
        # The share that failed on the sample is the share that would go into the next batch.
        left = left * (len(found) - good(found)) // len(found)
    # The text compares both sums, at 1 per batch request.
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
