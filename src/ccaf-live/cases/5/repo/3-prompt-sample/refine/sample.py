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

# Each area of billing, such as "refunds" -> its pull requests.
PullsByArea = dict[str, list[Pull]]

# The problems the checks found in one pull request's test file.
Problems = list[Problem]

# One sample round: each pull request's number -> the problems of its test file.
Round = dict[int, Problems]


#   Good practice: Test a prompt on a sample that covers every kind of input in the real workload, not on the newest few, so its gaps show before the batch.

#   Bad practice: Testing on the five newest pull requests, all journal fixes, hides how the prompt does on logins, refunds, payments and reports.

# pick(): picks the sample, one pull request of every area of billing.
#   def pick(...)      makes a function with this name; main() in
#                      refine/loop.py and submit() in ci/batch.py run it
#   pulls: list[Pull]  input: the 200 pull requests, 1001 to 1200
#   -> list[Pull]      returns five of them: 1005, 1053, 1101, 1149, 1197
def pick(pulls: list[Pull]) -> list[Pull]:
    # Step 1:

    # areas starts as an empty dict: each area's name -> its pull requests.
    areas: PullsByArea = {}

    # We put each pull request in the list of its area (setdefault() makes the empty list the first time).
    #   areas.setdefault(pull.area, [])  its area's list; a new [] at first
    #   .append(pull)                    adds the pull request at its end
    for pull in pulls:
        areas.setdefault(pull.area, []).append(pull)

    # We return one pull request from each area, at (2i + 1) / 10 of its list, so each of the five comes from another client (the brackets are a short for loop).
    #   enumerate(areas.values())  each area's list, numbered 0, 1, 2 ...
    #   for i, group in ...        i: the number, group: the list
    #   len(group) * (2 * i + 1)   for the first area: 40 * 1 = 40
    #   // (2 * len(areas))        divided by 10, the rest dropped: 4
    #   group[...]                 the pull request at that place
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

# enough(): says whether the sample passed, so that the batch may go.
#   def enough(...)  makes a function with this name; refine() in
#                    refine/loop.py and submit() in ci/batch.py run it
#   found: Round     input: each pull request -> its problems: {1005: []}
#   -> bool          returns True when the batch may go
def enough(found: Round) -> bool:
    # Step 6:

    # We return True only when the sample is not empty and the pull requests with good tests reach NEEDED (0.9) of it.
    #   bool(found)          False for an empty sample
    #   good(found)          how many have no problem at all: 5
    #   NEEDED * len(found)  0.9 * 5 = 4.5
    #   ... and ... >= ...   True when both hold: 4 of 5 is not enough
    return bool(found) and good(found) >= NEEDED * len(found)
