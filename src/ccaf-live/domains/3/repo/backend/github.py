"""
The pretend GitHub: one pull request with its diff and the comments on it.

Three things are as on the real one. A comment has to be on a line that the diff shows: with any other line, GitHub refuses
the whole review (422). Every comment stays, so a finding that is posted again is there twice. And a comment moves with its
line. When somebody changes that line, `line` becomes null.
"""

from __future__ import annotations

import difflib

from ci.request import BOT, diff_lines


class PullRequest:
    """`base` is the code on the main branch, `files` the code on the branch of the pull request."""

    def __init__(self, base: dict[str, str]):
        self.base, self.files, self.comments = base, dict(base), []

    def push(self, files: dict[str, str]) -> None:
        before, self.files = self.files, self.files | files
        for comment in self.comments:
            if comment["line"]:
                text, now = before[comment["path"]].splitlines()[comment["line"] - 1], self.files[comment["path"]].splitlines()
                comment["line"] = now.index(text) + 1 if text in now else None

    def diff(self) -> str:
        """What `git diff main...branch` prints."""
        parts = []
        for path in sorted(self.files):
            old, new = self.base.get(path), self.files[path]
            if old != new:
                lines = difflib.unified_diff((old or "").splitlines(), new.splitlines(), f"a/{path}" if old else "/dev/null", f"b/{path}", lineterm="")
                parts += [f"diff --git a/{path} b/{path}", *lines]
        return "\n".join(parts) + "\n"

    def review(self, post: dict) -> None:
        """POST /repos/{owner}/{repo}/pulls/{number}/reviews: every comment, or none when one of them is on a wrong line."""
        shown = {(path, number) for path, number, _ in diff_lines(self.diff()) if number}
        for comment in post["comments"]:
            if (comment["path"], comment["line"]) not in shown:
                raise ValueError(f"422: {comment['path']}:{comment['line']} is not a line of the diff")
        for comment in post["comments"]:
            self.comments.append({"id": len(self.comments) + 1, **comment, "original_line": comment["line"], "user": {"login": BOT}})
