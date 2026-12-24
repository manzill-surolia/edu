"""
From the passes to the pull request: a verdict, a place, a comment.

  confirmed, sure enough   its level decides: high closes the merge,
                           medium and low are a comment
  rejected, sure enough    dropped, with the reason in the log
  not sure enough          a person looks first, whatever the verdict
  no verdict               a person looks first

  - "Sure enough" was measured on earlier verdicts
    (backend/read_again.py).
  - It differs between a problem in one file and one between two.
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
    # Step 5: Enable calibrated review routing: the level says where a finding goes, a low confidence brings a person.
    #
    #   The check is a verification pass where the model self-reports confidence alongside each finding. "Post it from 0.85 on, else hide it" would hide a serious problem because it is hard to prove, and post a small one because it is easy to see.
    #
    #   Good practice: let the severity level decide where a finding goes, and use Claude's self-reported confidence only to send unsure ones to a person, never to hide them.
    #   Bad practice: filtering findings on one confidence number: it tracks how sure Claude is, not how much the problem matters, so serious, hard-to-prove ones get hidden.
    #
    #   So the level decides the place, and a confidence below its measured limit only calls a person, never hides a finding: route(finding, verdict, limits) gives where it goes and why.
    # takes(finding) says if it takes one file or two to see; each has its own limit, measured on earlier verdicts.
    limit = limits.get(takes(finding))
    # No verdict from the check: a person looks first.
    if verdict is None:
        return PERSON, "no verdict"
    # No limit, or a confidence below it: a person looks first, whatever the verdict.
    if limit is None or verdict["confidence"] < limit:
        return PERSON, f"{verdict['verdict']}, but only {verdict['confidence']:.2f} sure"
    # Rejected and sure enough: dropped, with the check's reason in the log.
    if verdict["verdict"] == "rejected":
        return DROPPED, verdict["why"]
    # Confirmed and sure enough: BY_LEVEL[level] decides; high closes the merge, medium and low are a comment.
    return BY_LEVEL[finding["level"]], ""
