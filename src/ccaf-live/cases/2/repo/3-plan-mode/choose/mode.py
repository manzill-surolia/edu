"""
C2.3 · Plan mode or direct execution, for one request

The exam's signs for a plan are many files, several good ways to do it, and a decision about the architecture. What they
have in common is the price of a wrong start: with one file you edit again, with 47 you throw work away. So the question
is always the same: is there something to decide, or are there many files to redo?
"""

from __future__ import annotations

from choose.survey import affected, files_with

MANY = 5  # files that change together. This team's number, not a rule of Claude Code


def size_of(request: dict, shop: dict[str, str]) -> int:
    """How many files the request touches, counted in the code."""
    return len(affected(shop) if request["finds"] is None else files_with(shop, request["finds"]))


def choose(request: dict, files: int) -> tuple[str, list[str]]:
    """(plan or direct, the reasons)"""
    # Step 2: One sign is enough for a plan: a decision that a person has to make, or many files to redo after a wrong
    # start. Without a sign the way is known, and a plan would only repeat the request: edit at once and test.
    reasons = [f"{files} files change together"] if files >= MANY else []
    reasons += [f"undecided: {question}" for question in request["undecided"]]
    return ("plan", reasons) if reasons else ("direct", ["few files, nothing to decide"])


def what_to_type(request: dict, mode: str) -> str:
    """There is no --plan flag. In a running session, Shift+Tab goes through the modes."""
    return f'claude --permission-mode {"plan" if mode == "plan" else "acceptEdits"} "{request["id"]}: {request["title"]}"'


def agreement(requests: list[dict], shop: dict[str, str]) -> tuple[int, int]:
    """Against the mode that the team wrote beside each request: (right with both signs, right with the file count alone)"""
    both = sum(choose(r, size_of(r, shop))[0] == r["team"] for r in requests)
    count_only = sum(choose(r | {"undecided": []}, size_of(r, shop))[0] == r["team"] for r in requests)
    return both, count_only
