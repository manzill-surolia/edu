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


#   Good practice: review a large change in focused requests, one per file plus one for the links between files, instead of asking one answer to cover everything.

#   Bad practice: sending a whole large change in one request, as one_pass does, and hoping a bigger context window helps: it doesn't, and the findings contradict each other.

def one_pass(client, pr: str) -> list[dict]:
    # Step 1:

    return ask(client, whole_request(pr))


def whole_request(pr: str) -> dict:
    rules = all_rules()
    return review_request(pr, rules, two_places(list(parts(rules)[REPORT])))


#   Good practice: review the model's work with a fresh call or a separate session that sees only the change and the rules, never the author's task or reasoning.

#   Bad practice: reviewing in the session that wrote the code, as by_author does: the model has already justified each choice there, so its review mostly agrees with itself.

def by_author(client, pr: str) -> list[dict]:
    # Step 2:

    task, report = AUTHOR[pr]
    request = whole_request(pr)
    # They go in as earlier messages, so this instance reads the change with its own reasons in view.
    written = [{"role": "user", "content": task}, {"role": "assistant", "content": report}]
    # The same request as one_pass(client, pr): only the history in front of it differs.
    return ask(client, request | {"messages": written + request["messages"]})


def own_words(pr: str, file: str) -> str:
    """What the author's report says about a file: the reason that it still has in view."""
    name = file.split("/")[-1]
    return next((line.removeprefix("- ") for line in AUTHOR[pr][1].splitlines() if name in line), "nothing about this file")
