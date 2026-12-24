"""
D4.6 · The review before: every file and every question in one request, and an author who checks its own work

Both get the same rules as the passes, for one file and for two, so the rules can't be what makes the difference. They are
kept to compare on the same pull request, and the tests hold what each one does wrong. No real review runs through them.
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
    # Step 1: One request for the whole change. WRONG for a large one: all files fit in, but one answer has to go into every
    # file and into every pair of files. Some get a close look and others a quick one, and the same line can be a problem in
    # one file and pass in the next. A larger context window doesn't help: the text was never too long.
    return ask(client, whole_request(pr))


def whole_request(pr: str) -> dict:
    rules = all_rules()
    return review_request(pr, rules, two_places(list(parts(rules)[REPORT])))


def by_author(client, pr: str) -> list[dict]:
    # Step 2: The same request, at the end of the conversation in which Claude wrote the change. WRONG: its own reasons are
    # still there. A decision that it has explained once looks right to it, so it doesn't ask again. "Now be critical" adds a
    # sentence and takes nothing away, and more thinking happens with the same reasons in view.
    task, report = AUTHOR[pr]
    request = whole_request(pr)
    written = [{"role": "user", "content": task}, {"role": "assistant", "content": report}]
    return ask(client, request | {"messages": written + request["messages"]})


def own_words(pr: str, file: str) -> str:
    """What the author's report says about a file: the reason that it still has in view."""
    name = file.split("/")[-1]
    return next((line.removeprefix("- ") for line in AUTHOR[pr][1].splitlines() if name in line), "nothing about this file")
