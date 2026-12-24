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
    # Step 1: Don't review a large change in one request: it brings attention dilution and contradictory findings.
    #
    #   One answer has to cover nine files and every pair of them, so some get a close look and others a quick one. The same line can be reported in abroad_file.py and pass in transfer_file.py. A larger context window doesn't help: the text was never too long.
    #
    #   Good practice: review a large change in focused requests, one per file plus one for the links between files, instead of asking one answer to cover everything.
    #   Bad practice: sending a whole large change in one request, as one_pass does, and hoping a bigger context window helps: it doesn't, and the findings contradict each other.
    #
    #   So the old desk shows the mistake: every file and both sets of rules in one request, one_pass(client, pr).
    # whole_request(pr) holds every file of the change and all_rules(); ask(client, request) reads one answer for all of it.
    return ask(client, whole_request(pr))


def whole_request(pr: str) -> dict:
    rules = all_rules()
    return review_request(pr, rules, two_places(list(parts(rules)[REPORT])))


def by_author(client, pr: str) -> list[dict]:
    # Step 2: Don't let the session that wrote the change review it: it is less likely to question its own decisions.
    #
    #   A model retains reasoning context from generation: the session that wrote PR-68 has already explained to itself why each choice is right, so it doesn't ask again. "Now be critical" adds a sentence and takes nothing away, and more thinking happens with the same reasons in view.
    #
    #   Good practice: review Claude's work with a fresh call or a separate session that sees only the change and the rules, never the author's task or reasoning.
    #   Bad practice: reviewing in the session that wrote the code, as by_author does: Claude has already justified each choice there, so its review mostly agrees with itself.
    #
    #   So the old desk shows the mistake: the same review request, with the author's own task and report in front of it, by_author(client, pr).
    # AUTHOR[pr] holds the task the author was given and its own report, with the reasons for its choices.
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
