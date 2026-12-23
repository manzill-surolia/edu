"""
C2.5 · The three GitHub calls of the review job, and a pretend GitHub for the offline run

  comments()          GET  /repos/{owner}/{repo}/pulls/{number}/comments     the inline comments that are there
  comment_on_line()   POST /repos/{owner}/{repo}/pulls/{number}/comments     one comment on one line of the diff
  comment()           POST /repos/{owner}/{repo}/issues/{number}/comments    one comment on the pull request itself

The workflow uses GitHub. Your computer always uses PretendGitHub, with --live too: it answers like GitHub does and
sends nothing. Needs the token permission "pull requests: write".
"""

from __future__ import annotations

import json


class Refused(Exception):
    """GitHub answered with an error."""

    def __init__(self, status: int, answer: str = ""):
        super().__init__(f"GitHub answered {status}: {answer[:200]}")
        self.status = status


class GitHub:
    """One pull request. `commit` is its last commit: the line numbers of a comment belong to it."""

    def __init__(self, repo: str, number: int | str, commit: str, token: str = ""):
        self.repo, self.number, self.commit, self.token = repo, number, commit, token

    def request(self, method: str, path: str, body: dict | None = None):
        import urllib.request

        return urllib.request.Request(
            f"https://api.github.com{path}", method=method, data=json.dumps(body).encode() if body else None,
            headers={"Accept": "application/vnd.github+json", "Authorization": f"Bearer {self.token}",
                     "X-GitHub-Api-Version": "2026-03-10"})

    def call(self, method: str, path: str, body: dict | None = None):
        import urllib.error
        import urllib.request

        try:
            with urllib.request.urlopen(self.request(method, path, body), timeout=30) as answer:
                return json.load(answer)
        except urllib.error.HTTPError as error:
            raise Refused(error.code, error.read().decode("utf-8", errors="replace")) from None

    def comments(self) -> list[dict]:
        found: list[dict] = []
        for page in range(1, 31):  # 100 a page
            batch = self.call("GET", f"/repos/{self.repo}/pulls/{self.number}/comments?per_page=100&page={page}")
            found += batch
            if len(batch) < 100:
                break
        return found

    def comment_on_line(self, path: str, line: int, body: str) -> bool:
        """False when GitHub doesn't take a comment there (422). Any other error is a real one and stops the job."""
        try:
            self.call("POST", f"/repos/{self.repo}/pulls/{self.number}/comments",
                      {"commit_id": self.commit, "path": path, "line": line, "side": "RIGHT", "body": body})
        except Refused as error:
            if error.status != 422:
                raise
            return False
        return True

    def comment(self, body: str) -> None:
        self.call("POST", f"/repos/{self.repo}/issues/{self.number}/comments", {"body": body})


class PretendGitHub(GitHub):
    """Keeps the comments in memory. Like GitHub, it refuses an inline comment on a line that the diff doesn't show."""

    def __init__(self, repo: str, number: int, commit: str, shown: set[tuple[str, int]]):
        super().__init__(repo, number, commit)
        self.shown = shown
        self.on_lines: list[dict] = []
        self.on_pull_request: list[dict] = []
        self.calls: list[str] = []  # the POST calls, in order

    def call(self, method: str, path: str, body: dict | None = None):
        if method == "GET":
            return list(self.on_lines)
        self.calls.append(f"{method} {path}")
        if "/pulls/" in path:
            if (body["path"], body["line"]) not in self.shown:
                raise Refused(422, "the line must be part of the diff")
            self.on_lines.append(body)
        else:
            self.on_pull_request.append(body)
        return body
