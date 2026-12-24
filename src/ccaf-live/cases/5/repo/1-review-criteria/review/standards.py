"""
C5.1 · The review standards as Claude gets them, and what is still missing in them

  python -m review.standards          print the text that every review gets (the CI job saves it in a file)
  python -m review.standards --check  list the gaps; exit code 1 if there is one

for_claude() takes .claude/CLAUDE.md, leaves out the notes for people and puts CONVENTIONS.md in place of its @ line.
Claude Code follows such a line by itself when it loads CLAUDE.md. With --bare it loads none, so this code has to.
gaps() compares the text with evals/history.json and with the schema. It reads files only and needs no Claude.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STANDARDS = ROOT / ".claude" / "CLAUDE.md"
SCHEMA = ROOT / ".claude" / "schemas" / "review-output.json"
HISTORY = ROOT / "evals" / "history.json"
REPORT = "Always report"  # the part whose ### names are the schema's categories
LEAVE_OUT = ("Depends on the place", "Never report")  # the parts whose ### names are patterns


def for_claude(path: Path = STANDARDS) -> str:
    # Step 3: The standards go to Claude together with CONVENTIONS.md, which the diff never shows: errors
    # go to a middleware, models check their input. A file that is missing stops the run. Without the
    # conventions the old false positives would come back, and nobody would know why.
    if not path.is_file():
        sys.exit(f"The review standards are not complete: {path.name} is missing. No review without them.")
    parts = re.split(r"(^```.*?^```$)", path.read_text(encoding="utf-8"), flags=re.S | re.M)
    for i in range(0, len(parts), 2):  # the text between the code examples; the examples stay as they are
        parts[i] = re.sub(r"<!--.*?-->\n?", "", parts[i], flags=re.S)
        parts[i] = re.sub(r"^@(\S+)$", lambda line: for_claude(path.parent / line[1]), parts[i], flags=re.M)
    return "".join(parts).strip()


def rules(text: str) -> dict[str, dict[str, str]]:
    """{part: {name: its text}} for the ## parts and the ### rules inside them."""
    parts = {}
    for part in re.split(r"^## ", text, flags=re.M)[1:]:
        title, *sections = re.split(r"^### ", part, flags=re.M)
        parts[title.splitlines()[0].strip()] = {s.splitlines()[0].strip(): s for s in sections}
    return parts


def categories() -> list[str]:
    """What a finding may be called. The schema holds the list, so Claude can't answer with another name."""
    issue = json.loads(SCHEMA.read_text(encoding="utf-8"))["properties"]["issues"]["items"]
    return issue["properties"]["category"]["enum"]


def history() -> list[dict]:
    return json.loads(HISTORY.read_text(encoding="utf-8"))


def dismissed(comments: list[dict]) -> dict[str, int]:
    # Step 1: Start from the comments that people dismissed, and count the reason they gave. This says what
    # the team doesn't want to hear. Claude can't know it, and a guess would bring rules nobody needs.
    counts: dict[str, int] = {}
    for item in comments:
        if item["outcome"] == "dismissed":
            counts[item["pattern"]] = counts.get(item["pattern"], 0) + 1
    return dict(sorted(counts.items(), key=lambda one: -one[1]))


def gaps(text: str) -> list[str]:
    """What the standards leave open: Claude would have to guess there."""
    parts = rules(text)
    report = parts.get(REPORT, {})
    leave_out = {name: body for part in LEAVE_OUT for name, body in parts.get(part, {}).items()}
    # Step 4: The schema and the standards must use the same names. A category without a definition is as
    # vague as "potential issue", and a definition that is no category can never be reported.
    found = [f"{name}: a category in the schema, but not defined" for name in categories() if name not in report]
    found += [f"{name}: defined, but not a category in the schema" for name in report if name not in categories()]
    found += [f"{name}: people dismiss it, but no rule leaves it out" for name in dismissed(history()) if name not in leave_out]
    found += [f"{name}: no code example" for name, body in (report | leave_out).items() if "```" not in body]
    return found


if __name__ == "__main__":
    if "--check" not in sys.argv:
        print(for_claude())
    else:
        found = gaps(for_claude())
        print("\n".join(found) or "No gaps.")
        sys.exit(1 if found else 0)
