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
    # Step 5: Comment inline only on diff lines; the rest go in the summary.
    #   Why: GitHub answers 422 to a comment on any other line.
    #   - Claude may read more files than the pull request changes,
    #     and an issue in one of them is still worth telling.
    #   - A loop that doesn't expect the 422 stops: later issues are lost.
    return (issue["path"], issue["line"]) in shown


def has_comment(issue: dict, comments: list[dict]) -> bool:
    # Step 7: Skip an issue that already has its comment.
    #   Why: the job runs after every push, and a comment must not come twice.
    #   - Same file, line and category: same issue, however Claude words it.
    #   - GitHub moves a comment's line when lines above it change,
    #     and drops it when that line changed: then a new comment is due.
    category = re.escape(issue["category"])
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
        # Step 6: Post one comment per issue, on its file and line.
        #   Why: an issue on its line is seen where the code is.
        #   - With the commit that the line number belongs to.
        #   - If GitHub refuses the line, the issue goes into the summary,
        #     so no issue gets lost on the way.
        elif github.comment_on_line(issue["path"], issue["line"], comment_text(issue)):
            done.on_line.append(issue)
        else:
            done.in_summary.append(issue)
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
