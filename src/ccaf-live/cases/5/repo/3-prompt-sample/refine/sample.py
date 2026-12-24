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


def pick(pulls: list[Pull]) -> list[Pull]:
    # Step 1: Pick one pull request from every area of the code.
    #   Why: the newest five would be of one kind; the batch would meet the
    #   other four first.
    #   - Each comes from another place in its list,
    #     so the five belong to five clients.
    areas: dict[str, list[Pull]] = {}
    for pull in pulls:
        areas.setdefault(pull.area, []).append(pull)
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


def enough(found: dict[int, list[Problem]]) -> bool:
    # Step 6: Let the batch go only when 90% of the sample pass.
    #   Why: the number is set before the first round, so nobody lowers it
    #   when a deadline is near.
    #   - In a sample of five, 90% means all five.
    return bool(found) and good(found) >= NEEDED * len(found)
