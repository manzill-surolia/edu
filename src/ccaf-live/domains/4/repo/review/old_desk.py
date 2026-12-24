"""
The review before: everything in one request, and the author checks.

Both get the same rules as the passes, for one file and for two,
so the rules can't be what makes the difference.
  - Kept to compare on the same pull request.
  - The tests hold what each one does wrong.
  - No real review runs through them.
"""

from __future__ import annotations

from backend.changes import AUTHOR
from criteria.request import LEAVE_OUT, REPORT, for_claude, parts, review_request
from review.instances import across_rules, ask, two_places


def all_rules() -> str:
    """The rules for one file, and between them the names that take two files."""
    between = "".join(f"### {body.rstrip()}\n\n" for body in parts(across_rules())[REPORT].values())
    return for_claude().replace(f"## {LEAVE_OUT}", f"{between}## {LEAVE_OUT}", 1)


def one_pass(client, pr: str) -> list[dict]:
    # Step 1: Don't review a large change in one request.
    #   Why: one answer has to cover every file and every pair of files.
    #   - Some get a close look, others a quick one.
    #   - The same line can be a problem in one file and pass in the next.
    #   - A larger context window doesn't help: the text was never too long.
    return ask(client, whole_request(pr))


def whole_request(pr: str) -> dict:
    rules = all_rules()
    return review_request(pr, rules, two_places(list(parts(rules)[REPORT])))


def by_author(client, pr: str) -> list[dict]:
    # Step 2: Don't let the session that wrote the change review it.
    #   Why: its own reasons are still there, so its decisions look right.
    #   - It doesn't ask again about what it has explained once.
    #   - "Now be critical" adds a sentence and takes nothing away.
    #   - More thinking happens with the same reasons in view.
    task, report = AUTHOR[pr]
    request = whole_request(pr)
    written = [{"role": "user", "content": task}, {"role": "assistant", "content": report}]
    return ask(client, request | {"messages": written + request["messages"]})


def own_words(pr: str, file: str) -> str:
    """What the author's report says about a file: the reason that it still has in view."""
    name = file.split("/")[-1]
    return next((line.removeprefix("- ") for line in AUTHOR[pr][1].splitlines() if name in line), "nothing about this file")
