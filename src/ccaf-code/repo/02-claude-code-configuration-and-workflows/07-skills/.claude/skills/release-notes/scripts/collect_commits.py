"""Collect commits since a tag and group them by Conventional Commit type.

Bundled script for the release-notes skill (topic 2.7). SKILL.md tells Claude to run
it, so only this script's OUTPUT enters the context, never its code. Deterministic work
(querying git, parsing, grouping) belongs in a script like this: it gives the same answer
every time and costs no model tokens.

Run:
  python collect_commits.py            commits since the latest tag (inside a git repo)
  python collect_commits.py v1.2.0     commits since v1.2.0
  python collect_commits.py --demo     offline demo with built-in sample commits
"""
from __future__ import annotations

import json
import re
import subprocess
import sys

# Conventional Commits: "type(scope)!: subject". The "!" or a "BREAKING CHANGE:" line
# in the body marks a breaking change.
PATTERN = re.compile(r"^(?P<type>\w+)(?:\((?P<scope>[^)]*)\))?(?P<bang>!)?:\s*(?P<subject>.+)$")

DEMO_LOG = [
    ("a1b2c3d", "feat(export): add CSV export for refunds", ""),
    ("b2c3d4e", "fix(email): show partial refunds correctly", ""),
    ("c3d4e5f", "feat(api)!: store refund amounts as integer cents", "BREAKING CHANGE: amounts are cents"),
    ("d4e5f6a", "chore: bump ruff to 0.9", ""),
    ("e5f6a7b", "Merge branch 'main' into feat/export", ""),
]


def git(*args: str) -> str:
    """Run a git command and return its stdout, or exit with a clear message."""
    try:
        return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"git {' '.join(args)} failed: {exc}")


def read_log(since: str | None) -> list[tuple[str, str, str]]:
    """Return (sha, subject, body) for each commit since the tag."""
    if since is None:
        since = git("describe", "--tags", "--abbrev=0").strip()
    # \x1f separates fields and \x1e separates commits, so subjects may contain anything.
    raw = git("log", f"{since}..HEAD", "--no-merges", "--format=%h%x1f%s%x1f%b%x1e")
    commits = []
    for record in raw.split("\x1e"):
        if record.strip():
            sha, subject, body = (record.strip("\n").split("\x1f") + ["", ""])[:3]
            commits.append((sha, subject, body))
    return commits


def group(commits: list[tuple[str, str, str]]) -> dict[str, list[dict[str, str]]]:
    """Group commits into breaking / feat / fix / other."""
    groups: dict[str, list[dict[str, str]]] = {"breaking": [], "feat": [], "fix": [], "other": []}
    for sha, subject, body in commits:
        if subject.startswith("Merge "):
            continue  # merge commits repeat other commits' content
        m = PATTERN.match(subject)
        entry = {"sha": sha, "subject": m["subject"] if m else subject, "scope": (m["scope"] or "") if m else ""}
        if m and (m["bang"] or "BREAKING CHANGE" in body):
            groups["breaking"].append(entry)
        elif m and m["type"] in ("feat", "fix"):
            groups[m["type"]].append(entry)
        else:
            groups["other"].append(entry)
    return groups


def main(argv: list[str]) -> None:
    if argv and argv[0] == "--demo":
        commits = DEMO_LOG
    else:
        commits = read_log(argv[0] if argv else None)
    print(json.dumps(group(commits), indent=2))


if __name__ == "__main__":
    main(sys.argv[1:])
