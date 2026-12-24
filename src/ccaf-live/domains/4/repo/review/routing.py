"""
D4.6 · From the passes to the pull request: a verdict for each finding, where it goes, and one comment for each line

  confirmed, and sure enough   its level decides: high closes the merge, medium and low are a comment
  rejected, and sure enough    dropped, with the reason in the log
  not sure enough              a person looks first, whatever the verdict is
  no verdict                   a person looks first

How sure is sure enough was measured on earlier verdicts (backend/read_again.py), and it differs between a problem in one
file and a problem between two.
"""

from __future__ import annotations

from collections import Counter

from criteria.request import LEVELS
from review.measure import as_share

CLOSES, COMMENT, PERSON, DROPPED = "closes the merge", "a comment", "a person first", "dropped"
BY_LEVEL = {"high": CLOSES, "medium": COMMENT, "low": COMMENT}
ONE, TWO = "one file", "two files"


def takes(finding: dict) -> str:
    """What it takes to see the problem."""
    return ONE if (finding.get("other_file") or finding["file"]) == finding["file"] else TWO


def join(findings: list[dict]) -> list[dict]:
    """One comment for each line, with every text and the highest level. Two passes can name the same line. They are joined
    only now, after the check: one verdict for both texts could drop a real problem together with a wrong claim."""
    lines: dict[tuple[str, int], dict] = {}
    for finding in findings:
        place = finding["file"], finding["line"]
        if place not in lines:
            lines[place] = dict(finding)
            continue
        first = lines[place]
        if finding["problem"] != first["problem"]:
            first["problem"] += f". Also: {finding['problem']}"
        first["level"] = min(first["level"], finding["level"], key=LEVELS.index)
    return list(lines.values())


def by_id(judged: list[dict], claims: list[dict]) -> dict[str, dict]:
    """{id: its verdict}. A claim that was judged twice has no verdict, and an id that doesn't exist is ignored."""
    times = Counter(entry["id"] for entry in judged)
    known = {claim["id"] for claim in claims if times[claim["id"]] == 1}
    return {entry["id"]: entry | {"verdict": entry["verdict"].casefold(), "confidence": as_share(entry["confidence"])}
            for entry in judged if entry["id"] in known}


def route(finding: dict, verdict: dict | None, limits: dict[str, float | None]) -> tuple[str, str]:
    # Step 5: The level says how bad a problem is, the confidence how sure the check is of its verdict. So the level decides
    # where a finding goes, and the confidence only if a person looks first. WRONG: "post it from 0.85 on, else hide it".
    # That hides a serious problem because it is hard to prove, and posts a small one because it is easy to see.
    limit = limits.get(takes(finding))
    if verdict is None:
        return PERSON, "no verdict"
    if limit is None or verdict["confidence"] < limit:
        return PERSON, f"{verdict['verdict']}, but only {verdict['confidence']:.2f} sure"
    if verdict["verdict"] == "rejected":
        return DROPPED, verdict["why"]
    return BY_LEVEL[finding["level"]], ""
