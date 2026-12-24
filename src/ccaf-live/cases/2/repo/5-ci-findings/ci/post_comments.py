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


def takes_comment(issue: dict, shown: set[tuple[str, int]]) -> bool:
    # Step 5: Post inline comments at specific line numbers only on lines of the diff; the rest go in the summary.
    #
    #   Claude may read more files than the pull request changes; in the scripted run its issue in src/lib/db.js, line 6, is on no line of the diff, where GitHub answers 422 to an inline comment.
    #
    #   Good practice: check each finding's file and line against the diff before posting it inline, since Claude may report on files the pull request didn't change.
    #   Bad practice: posting every finding as an inline comment: GitHub refuses a line outside the diff, and that finding is lost unless it goes in the summary.
    #
    #   So each issue is checked against the lines that the diff shows before anything is posted: takes_comment(issue, shown) says whether it can go on its line.
    # shown holds a (path, line) pair for every line of the new files that the diff shows.
    return (issue["path"], issue["line"]) in shown


def has_comment(issue: dict, comments: list[dict]) -> bool:
    # Step 7: Avoid duplicate comments when re-running reviews after new commits: skip an issue that has its comment.
    #
    #   The job runs after every push, so the SQL injection on line 10 of src/api/auth.js would get a second comment each time, however Claude words it.
    #
    #   Good practice: before posting, skip a finding that already has a comment on the same file, line and category; don't compare wording, as Claude words an issue differently each run.
    #   Bad practice: posting every finding again after each push: the same SQL injection gets a new comment every time, and comparing comment text won't catch it.
    #
    #   So code, not Claude, compares the issue with the comments from earlier pushes: has_comment(issue, comments) looks for the same file, line and category.
    # The category is matched in the "[SEVERITY] category: " start of the comment, as comment_text(issue) writes it.
    category = re.escape(issue["category"])
    # GitHub moves a comment's line when lines above it change, and drops it when that line changed: then no comment matches, and a new one is due.
    return any((c.get("path"), c.get("line")) == (issue["path"], issue["line"])
               and re.match(rf"\[[A-Z]+\] {category}: ", c.get("body") or "") for c in comments)


def post(review: dict, shown: set[tuple[str, int]], github: GitHub) -> Posted:
    """Post what is new. Returns what went where."""
    done, there = Posted(), github.comments()
    for issue in issues_of(review):
        if not takes_comment(issue, shown):
            done.in_summary.append(issue)
        elif has_comment(issue, there):
            done.already.append(issue)
        # Step 6: Workflow posts inline comments at specific lines: one comment per issue, on its file and line.
        #
        #   An issue on its line is seen where the code is: the developer opens src/api/auth.js in the pull request and finds the comment on its SQL injection right under line 10.
        #
        #   Good practice: post one inline comment per finding, on its file and line, most serious first, so the developer sees each of Claude's issues right where the code is.
        #   Bad practice: posting the whole review as one long comment: the developer must match each issue to its line by hand, and minor ones bury the serious ones.
        #
        #   So every issue that takes a comment gets one call, with the commit its line number belongs to: post(review, shown, github) goes through them, the most serious first.
        # github.comment_on_line(path, line, body) posts comment_text(issue) and returns False when GitHub refuses the line with a 422.
        elif github.comment_on_line(issue["path"], issue["line"], comment_text(issue)):
            done.on_line.append(issue)
        # A refused line puts the issue in the summary, so no issue gets lost on the way.
        else:
            done.in_summary.append(issue)
    # summary_text(review, done) counts the levels and lists what is not on a line; github.comment(body) posts it once.
    done.summary = summary_text(review, done)
    github.comment(done.summary)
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
