"""
The sample: which five pull requests, one round, and the batch's gate.

  pick(pulls)                       one pull request of every area
  try_sample(client, sample, text)  {pull request: its tests' problems}
  show(found, log)                  which problem is in which pulls
  enough(found)                     True when the batch may go
"""

from __future__ import annotations

from checks.generated import BROKEN, Problem, problems
from pull_requests.backlog import Pull
from refine.request import read_code, request_for

NEEDED = 0.9  # the share of the sample that has to pass


#   Good practice: Test a prompt on a sample that covers every kind of input in the real workload, not on the newest few, so its gaps show before the batch.

#   Bad practice: Testing on the five newest pull requests, all journal fixes, hides how the prompt does on logins, refunds, payments and reports.

# We define pick(): it picks the sample, one pull request of every area of billing, as a list (-> list[Pull]).
def pick(pulls: list[Pull]) -> list[Pull]:
    # Step 1:

    # areas starts as an empty dict: area name -> its pull requests.
    areas: dict[str, list[Pull]] = {}

    # We put each pull request in the list of its area; setdefault() makes the empty list the first time.
    for pull in pulls:
        areas.setdefault(pull.area, []).append(pull)

    # Group i gives the one at (2i + 1) / 10 of its length (enumerate() numbers the groups 0, 1, 2 ...), so each of the five comes from another client.
    return [group[len(group) * (2 * i + 1) // (2 * len(areas))] for i, group in enumerate(areas.values())]


def try_sample(client, sample: list[Pull], text: str) -> dict[int, list[Problem]]:
    """One round: ask for the tests of every pull request in the sample, and check them."""
    found = {}
    for pull in sample:
        code, why = read_code(client.messages.create(**request_for(pull, text)))
        found[pull.number] = problems(pull, code) if code else [Problem(BROKEN, why)]
    return found


def good(found: dict[int, list[Problem]]) -> int:
    """How many pull requests have no problem at all."""
    return sum(not one for one in found.values())


def by_kind(found: dict[int, list[Problem]]) -> dict[str, dict[int, str]]:
    """{kind of problem: {pull request: what the check says}}."""
    kinds: dict[str, dict[int, str]] = {}
    for number, some in found.items():
        for problem in some:
            kinds.setdefault(problem.kind, {}).setdefault(number, problem.text)
    return kinds


def show(found: dict[int, list[Problem]], log) -> None:
    log(f"[3] {good(found)} of {len(found)} pull requests have good tests")
    for kind, texts in by_kind(found).items():
        log(f"    {kind}: {', '.join(map(str, texts))}")
        log("      {}: {}".format(*next(iter(texts.items()))))  # one example is enough to write the rule


#   Good practice: Write the pass mark down before the first sample round and send the batch only when the sample reaches it, so a deadline can't lower it.

#   Bad practice: Letting 4 of 5 (80%) through carries the prompt's gap into about 40 of the 200 batch requests.

# We define enough(): it says whether the sample passed, True when the batch may go (-> bool).
def enough(found: dict[int, list[Problem]]) -> bool:
    # Step 6:

    # The sample must not be empty (bool(found)), and the number of pull requests with good tests, good(found), must reach NEEDED (0.9) of the sample.
    return bool(found) and good(found) >= NEEDED * len(found)
