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

# one_pass(): reviews the whole change in one request, the old way.
#   def one_pass(...)  makes a function with this name
#   client             the connection to the model
#   pr: str            input: the pull request's number, "PR-68"
#   -> list[dict]      returns the findings, each one a dict
def one_pass(client, pr: str) -> list[dict]:
    # Step 1:

    # WRONG on purpose: we return what one answer finds, and it has to cover every file and every pair of files.
    #   whole_request(pr)  one request: all files of the change, with
    #                      the rules for one file and for two
    #   ask(client, ...)   sends it to a new instance; gives its findings
    return ask(client, whole_request(pr))


def whole_request(pr: str) -> dict:
    rules = all_rules()
    return review_request(pr, rules, two_places(list(parts(rules)[REPORT])))


#   Good practice: review the model's work with a fresh call or a separate session that sees only the change and the rules, never the author's task or reasoning.

#   Bad practice: reviewing in the session that wrote the code, as by_author does: the model has already justified each choice there, so its review mostly agrees with itself.

# by_author(): the same review, in the session that wrote the code.
#   def by_author(...)  makes a function with this name
#   client              the connection to the model
#   pr: str             input: the pull request's number, "PR-68"
#   -> list[dict]       returns the findings, each one a dict
def by_author(client, pr: str) -> list[dict]:
    # Step 2:

    # AUTHOR[pr] holds two texts of the session that wrote the change: what it was asked to do, and its own report.
    #   AUTHOR[pr]          finds the two texts by the pull request's number
    #   task, report = ...  fills two names at once, in this order
    task, report = AUTHOR[pr]

    # whole_request(pr) builds the request that one_pass() sends: all files of the change, and all rules.
    request = whole_request(pr)

    # They go in as earlier messages, so this instance reads the change with its own reasons in view.
    #   [{...}, {...}]       a list of two messages
    #   "role": "user"       the first one is ours: the task
    #   "role": "assistant"  the second is the model's own: its report
    written = [{"role": "user", "content": task}, {"role": "assistant", "content": report}]

    # The same request as one_pass(client, pr): only the history in front of it differs.
    #   request["messages"]  the one message that holds the change
    #   written + ...        joins the two lists: task, report, the change
    #   request | {...}      a new dict with the keys of both; these
    #                        messages take the place of the old ones
    #   ask(client, ...)     sends it; gives the findings
    return ask(client, request | {"messages": written + request["messages"]})


def own_words(pr: str, file: str) -> str:
    """What the author's report says about a file: the reason that it still has in view."""
    name = file.split("/")[-1]
    return next((line.removeprefix("- ") for line in AUTHOR[pr][1].splitlines() if name in line), "nothing about this file")
