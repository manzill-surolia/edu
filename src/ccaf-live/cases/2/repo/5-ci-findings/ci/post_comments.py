"""
Turns a review into GitHub comments: one per issue on its line, a summary.

It is the workflow's last step.
  - exit code 0: the comments are posted.
  - exit code 2: there is no review to post; the check turns red.
  - The workflow sets GITHUB_REPOSITORY, GITHUB_TOKEN, PR_NUMBER, HEAD_SHA.

Run:
  python3 -m ci.post_comments review-findings.json pr.diff
"""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from ci.diff_lines import load, read_diff
from ci.github_api import GitHub
from ci.read_result import read_result

LEVELS = ("CRITICAL", "HIGH", "MEDIUM", "LOW")  # the most serious first
SERIOUS = {"CRITICAL", "HIGH"}


@dataclass
class Posted:
    on_line: list[dict] = field(default_factory=list)  # new inline comments
    already: list[dict] = field(default_factory=list)  # issues whose comment was there before
    in_summary: list[dict] = field(default_factory=list)  # issues on a line that can't take a comment
    summary: str = ""


def issues_of(review: dict) -> list[dict]:
    """Every issue with its file's path, the most serious first."""
    found = [{**issue, "path": file["path"], "line": int(issue["line"])} for file in review["files"] for issue in file["issues"]]
    return sorted(found, key=lambda issue: LEVELS.index(issue["severity"]))


def comment_text(issue: dict) -> str:
    fix = f"\n\nSuggestion: {issue['suggestion']}" if issue.get("suggestion") else ""
    return f"[{issue['severity']}] {issue['category']}: {issue['message']}{fix}"


#   Good practice: check each finding's file and line against the diff before posting it inline, since the model may report on files the pull request didn't change.

#   Bad practice: posting every finding as an inline comment: GitHub refuses a line outside the diff, and that finding is lost unless it goes in the summary.

# We define takes_comment(): it answers True when the issue's file and line are in the diff, the only places GitHub takes an inline comment.
def takes_comment(issue: dict, shown: set[tuple[str, int]]) -> bool:
    # Step 5:

    # We look the pair (path, line) up in shown, the set of lines the diff shows.
    return (issue["path"], issue["line"]) in shown


#   Good practice: before posting, skip a finding that already has a comment on the same file, line and category; don't compare wording, as the model words an issue differently each run.

#   Bad practice: posting every finding again after each push: the same SQL injection gets a new comment every time, and comparing comment text won't catch it.

# We define has_comment(): it answers True when a comment from an earlier push is on the same file, line and category as this issue.
def has_comment(issue: dict, comments: list[dict]) -> bool:
    # Step 7:

    # re.escape makes the category safe to put in a pattern: a sign such as "." or "(" in it is then taken as itself.
    category = re.escape(issue["category"])

    # A comment matches when its path and line are the issue's and its body starts with "[LEVEL] category: " (re.match); GitHub moves or drops a comment whose line changed, and then a new one is due.
    return any((c.get("path"), c.get("line")) == (issue["path"], issue["line"])
               and re.match(rf"\[[A-Z]+\] {category}: ", c.get("body") or "") for c in comments)


# We define post(): it posts what is new and returns a Posted that says what went where: on a line, already there, or in the summary.
def post(review: dict, shown: set[tuple[str, int]], github: GitHub) -> Posted:
    # We start an empty Posted, and github.comments() gives the comments the pull request has already.
    done, there = Posted(), github.comments()

    # We go through every issue, the most serious first (issues_of sorts them by level).
    for issue in issues_of(review):
        # If the issue's line is not in the diff (takes_comment() says False), it goes in the summary.
        if not takes_comment(issue, shown):
            done.in_summary.append(issue)

        # If has_comment() finds a comment for it from an earlier push, we note it in done.already and post nothing new.
        elif has_comment(issue, there):
            done.already.append(issue)

        #   Good practice: post one inline comment per finding, on its file and line, most serious first, so the developer sees each of the model's issues right where the code is.

        #   Bad practice: posting the whole review as one long comment: the developer must match each issue to its line by hand, and minor ones bury the serious ones.

        # Step 6:

        # Otherwise github.comment_on_line() posts comment_text(issue) on its file and line; when GitHub takes it (True), we note it in done.on_line.
        elif github.comment_on_line(issue["path"], issue["line"], comment_text(issue)):
            done.on_line.append(issue)

        # A refused line puts the issue in the summary, so no issue gets lost on the way.
        else:
            done.in_summary.append(issue)

    # summary_text(review, done) counts the levels and lists what is not on a line.
    done.summary = summary_text(review, done)

    # github.comment(done.summary) posts the summary once, as a comment on the pull request.
    github.comment(done.summary)

    # We return what went where.
    return done


def overall(review: dict) -> str:
    """Claude's status, unless its own issues say something else: a serious issue is never "APPROVED"."""
    status = review["overall_status"]
    serious = any(issue["severity"] in SERIOUS for issue in issues_of(review))
    return "CHANGES_REQUESTED" if status == "APPROVED" and serious else status


def summary_text(review: dict, done: Posted) -> str:
    levels = [issue["severity"] for issue in issues_of(review)]
    counts = ", ".join(f"{levels.count(level)} {level}" for level in LEVELS if level in levels)
    parts = ["## Claude Code Review Results", f"Overall: {overall(review)}", f"Issues: {counts or 'none'}", review["summary"]]
    for title, issues in (("Not on a line of this diff:", done.in_summary),
                          ("Still open, with a comment from an earlier push:", done.already)):
        if issues:
            lines = [f"- {issue['path']}:{issue['line']} " + comment_text(issue).replace("\n\n", " ") for issue in issues]
            parts.append("\n".join([title, *lines]))
    if good := [f"- {file['path']}: {text}" for file in review["files"] for text in file.get("positive_observations") or []]:
        parts.append("Done well:\n" + "\n".join(good))
    return "\n\n".join(parts)


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit("usage: python3 -m ci.post_comments review-findings.json pr.diff")
    result = Path(sys.argv[1])
    review, reason = read_result(result.read_text(encoding="utf-8") if result.is_file() else "")
    if review is None:
        print(f"The review did not finish ({reason}). Nothing was posted. Run the job again.")
        sys.exit(2)
    env = os.environ
    github = GitHub(env["GITHUB_REPOSITORY"], env["PR_NUMBER"], env["HEAD_SHA"], env["GITHUB_TOKEN"])
    done = post(review, read_diff(load(sys.argv[2]))[1], github)
    print(f"{len(done.on_line)} new inline comments, {len(done.already)} there before, {len(done.in_summary)} in the summary")


if __name__ == "__main__":
    main()
