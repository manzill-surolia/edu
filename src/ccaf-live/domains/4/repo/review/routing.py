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

# Names for the types below, from the inside out.
# One place in the change: a file and a line, ("paydesk/refund.py", 7)
Place = tuple[str, int]

# Each place -> the one comment for it: {("paydesk/refund.py", 7): {...}}
ByPlace = dict[Place, dict]


def takes(finding: dict) -> str:
    """What it takes to see the problem."""
    return ONE if (finding.get("other_file") or finding["file"]) == finding["file"] else TWO


def join(findings: list[dict]) -> list[dict]:
    """One comment for each line, with every text and the highest level. Two passes can name the same line. They are joined
    only now, after the check: one verdict for both texts could drop a real problem together with a wrong claim."""
    lines: ByPlace = {}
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


#   Good practice: let the severity level decide where a finding goes, and use the model's self-reported confidence only to send unsure ones to a person, never to hide them.

#   Bad practice: filtering findings on one confidence number: it tracks how sure the model is, not how much the problem matters, so serious, hard-to-prove ones get hidden.

# route(): decides where one finding goes, and says why.
#   def route(...)        makes a function with this name
#   finding: dict         input: one finding of a pass, with its "level"
#   verdict: dict | None  input: what the check said about it, or None
#                         when the check gave no verdict
#   limits: dict[...]     input: the confidence that is sure enough,
#                         {"one file": 0.7, "two files": 0.9}
#   -> tuple[str, str]    returns two texts: where it goes, and why
def route(finding: dict, verdict: dict | None, limits: dict[str, float | None]) -> tuple[str, str]:
    # Step 5:

    # The confidence that is sure enough for this kind of problem, measured on earlier verdicts.
    #   takes(finding)   "one file" or "two files": what it takes to
    #                    see the problem
    #   limits.get(...)  the limit for that, 0.7 or 0.9; None when
    #                    no limit is known for it
    limit = limits.get(takes(finding))

    # No verdict from the check: a person looks first (return A, B gives back two texts: where it goes, and why).
    if verdict is None:
        return PERSON, "no verdict"

    # No limit, or a confidence below it: a person looks first, whatever the verdict.
    #   limit is None          no confidence is known to be sure enough
    #   verdict["confidence"]  how sure the check is of its verdict: 0.8
    #   < limit                below what is sure enough: 0.9
    #   f"..."                 a text; each { } is filled with a value
    #   {verdict['verdict']}   the verdict: "confirmed" or "rejected"
    #   {...:.2f}              the confidence with two decimals: 0.80
    if limit is None or verdict["confidence"] < limit:
        return PERSON, f"{verdict['verdict']}, but only {verdict['confidence']:.2f} sure"

    # Rejected and sure enough: dropped, with the check's reason in the log.
    if verdict["verdict"] == "rejected":
        return DROPPED, verdict["why"]

    # Confirmed and sure enough: the level decides. High closes the merge, medium and low are a comment.
    #   finding["level"]  the finding's level: "high"
    #   BY_LEVEL[...]     where that level goes: "closes the merge"
    #   ""                an empty text: no reason is needed
    return BY_LEVEL[finding["level"]], ""
