"""
Plan mode or direct execution, for one request.

The question is the price of a wrong start:
  - with one file, you edit it again;
  - with 47 files, you throw work away.
So ask: is there something to decide, or many files to redo?
"""

from __future__ import annotations

from choose.survey import affected, files_with

MANY = 5  # files that change together. This team's number, not a rule of Claude Code

# Why a request gets its mode: ["47 files change together", ...].
Reasons = list[str]

# The mode and its reasons: ("plan", Reasons).
Choice = tuple[str, Reasons]


def size_of(request: dict, shop: dict[str, str]) -> int:
    """How many files the request touches, counted in the code."""
    return len(affected(shop) if request["finds"] is None else files_with(shop, request["finds"]))


#   Good practice: use plan mode when a change spans many files or has more than one valid approach; edit directly for a small fix whose cause is clear.

#   Bad practice: letting the model edit a large migration directly (demo/direct/): it picks an approach on its own, and a missing user now gets a 500 instead of a 404.

# choose(): says "plan" or "direct" for one request, with the reasons, from its number of files and its undecided questions.
#   def choose(...)  makes a function with this name; agreement() and
#                    main() in session/migrate.py run it
#   request: dict    input: one request of demo/requests.json,
#                    {"id": "SHOP-140", "undecided": [...], ...}
#   files: int       input: how many files it touches, 47
#   -> Choice        returns the mode and the reasons, ("plan",
#                    ["47 files change together", ...])
def choose(request: dict, files: int) -> Choice:
    # Step 2:

    # We start with no reasons.
    reasons = []

    # If MANY files (5) or more change together, a wrong start costs a lot of work, so that is a reason to plan.
    if files >= MANY:
        reasons.append(f"{files} files change together")

    # We go through the request's undecided questions: each is a choice between valid approaches that a person still has to make.
    for question in request["undecided"]:
        # We add it as a reason to plan.
        reasons.append(f"undecided: {question}")

    # With any reason, we return "plan" and the reasons.
    if reasons:
        return "plan", reasons

    # With none, the way is known, so we return "direct" (direct execution: edit at once and run the tests).
    return "direct", ["few files, nothing to decide"]


def what_to_type(request: dict, mode: str) -> str:
    """There is no --plan flag. In a running session, Shift+Tab goes through the modes."""
    return f'claude --permission-mode {"plan" if mode == "plan" else "acceptEdits"} "{request["id"]}: {request["title"]}"'


def agreement(requests: list[dict], shop: dict[str, str]) -> tuple[int, int]:
    """Against the mode that the team wrote beside each request: (right with both signs, right with the file count alone)"""
    both = sum(choose(r, size_of(r, shop))[0] == r["team"] for r in requests)
    count_only = sum(choose(r | {"undecided": []}, size_of(r, shop))[0] == r["team"] for r in requests)
    return both, count_only
