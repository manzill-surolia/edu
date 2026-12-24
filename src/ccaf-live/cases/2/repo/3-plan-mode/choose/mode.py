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


def size_of(request: dict, shop: dict[str, str]) -> int:
    """How many files the request touches, counted in the code."""
    return len(affected(shop) if request["finds"] is None else files_with(shop, request["finds"]))


def choose(request: dict, files: int) -> tuple[str, list[str]]:
    """(plan or direct, the reasons)"""
    # Step 2: Choose plan mode for large-scale changes or multiple valid approaches, and direct execution for the rest.
    #
    #   With 47 files and an open choice between wrapping Express and replacing it, a wrong start throws away work; a one-file fix with a clear cause, such as SHOP-141, is just edited again if it is wrong.
    #
    #   Good practice: use plan mode when a change spans many files or has more than one valid approach; edit directly for a small fix whose cause is clear.
    #   Bad practice: letting Claude edit a large migration directly (demo/direct/): it picks an approach on its own, and a missing user now gets a 500 instead of a 404.
    #
    #   So the mode follows from those two signs, and either one is enough: choose(request, files) returns plan or direct, with its reasons.
    # A large-scale change is MANY files or more that change together; MANY is this team's number, 5, not a rule of Claude Code.
    reasons = [f"{files} files change together"] if files >= MANY else []
    # Every question in the request's undecided list is a choice between valid approaches that a person still has to make.
    reasons += [f"undecided: {question}" for question in request["undecided"]]
    # With no sign the way is known, so direct execution: edit at once and run the tests.
    return ("plan", reasons) if reasons else ("direct", ["few files, nothing to decide"])


def what_to_type(request: dict, mode: str) -> str:
    """There is no --plan flag. In a running session, Shift+Tab goes through the modes."""
    return f'claude --permission-mode {"plan" if mode == "plan" else "acceptEdits"} "{request["id"]}: {request["title"]}"'


def agreement(requests: list[dict], shop: dict[str, str]) -> tuple[int, int]:
    """Against the mode that the team wrote beside each request: (right with both signs, right with the file count alone)"""
    both = sum(choose(r, size_of(r, shop))[0] == r["team"] for r in requests)
    count_only = sum(choose(r | {"undecided": []}, size_of(r, shop))[0] == r["team"] for r in requests)
    return both, count_only
