"""
The review standards as Claude gets them, and what is still missing.

  python -m review.standards          the text every review gets
                                      (the CI job saves it in a file)
  python -m review.standards --check  the gaps; exit code 1 if any

for_claude() reads .claude/CLAUDE.md without the notes for people.
  - It puts CONVENTIONS.md in place of the @ line.
  - Claude Code follows that line by itself; with --bare it loads
    no CLAUDE.md, so this code has to.
gaps() compares the text with evals/history.json and the schema.
  - It reads files only and needs no Claude.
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


#   Good practice: Send your team's conventions with the diff: a diff shows only the lines that changed, never the conventions that make them right.

#   Bad practice: Reviewing the diff alone brings back false positives like "Missing error handling" in a route whose errors the middleware already catches.

def for_claude(path: Path = STANDARDS) -> str:
    # Step 3:

    if not path.is_file():
        sys.exit(f"The review standards are not complete: {path.name} is missing. No review without them.")
    # re.split() cuts the text at the ``` code examples and keeps them: the even parts are the text between, the odd parts the examples.
    parts = re.split(r"(^```.*?^```$)", path.read_text(encoding="utf-8"), flags=re.S | re.M)
    # Only the text between the code examples is changed; the examples stay exactly as they are.
    for i in range(0, len(parts), 2):
        # The <!-- --> notes for people, such as the file's header and its Step comment, are taken out: Claude needs the rules only.
        parts[i] = re.sub(r"<!--.*?-->\n?", "", parts[i], flags=re.S)
        # The line @../CONVENTIONS.md is replaced by that file's text, read by for_claude(path) itself, as Claude Code follows an @ line.
        parts[i] = re.sub(r"^@(\S+)$", lambda line: for_claude(path.parent / line[1]), parts[i], flags=re.M)
    # Joined again, it is the one text that build_command(prompt, standards) passes in with --append-system-prompt.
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


#   Good practice: Build review rules from the comments your team actually dismissed, most common first: Claude can't know what your team accepts unless you tell it.

#   Bad practice: Writing rules from a guess adds rules nobody needs and misses the patterns people wave away most, like error handling the middleware already does.

def dismissed(comments: list[dict]) -> dict[str, int]:
    # Step 1:

    counts: dict[str, int] = {}
    for item in comments:
        # Only comments with the outcome "dismissed" count: the "fixed" ones were real bugs, which the review must keep finding.
        if item["outcome"] == "dismissed":
            # Each dismissed comment adds one to the pattern that was named for it, such as express_middleware.
            counts[item["pattern"]] = counts.get(item["pattern"], 0) + 1
    # Sorted by count, so the pattern that people dismissed most often comes first.
    return dict(sorted(counts.items(), key=lambda one: -one[1]))


def gaps(text: str) -> list[str]:
    """What the standards leave open: Claude would have to guess there."""
    parts = rules(text)
    report = parts.get(REPORT, {})
    leave_out = {name: body for part in LEAVE_OUT for name, body in parts.get(part, {}).items()}

    #   Good practice: Define in the prompt every category your JSON schema allows: the schema fixes the names Claude may answer with, not what each one means.

    #   Bad practice: A schema category the standards never define leaves Claude to guess what it covers, as vague as "potential issue".

    # Step 4:

    found = [f"{name}: a category in the schema, but not defined" for name in categories() if name not in report]
    # The other way round: a rule under "Always report" that the schema doesn't list could never be reported.
    found += [f"{name}: defined, but not a category in the schema" for name in report if name not in categories()]
    # dismissed(history()) lists the patterns people waved away; each needs a rule under "Depends on the place" or "Never report".
    found += [f"{name}: people dismiss it, but no rule leaves it out" for name in dismissed(history()) if name not in leave_out]
    # Every rule needs a code example, a fenced block in its text, so Claude can see on which side a line falls.
    found += [f"{name}: no code example" for name, body in (report | leave_out).items() if "```" not in body]
    # An empty list means no gaps; python -m review.standards --check exits with 1 when there are any.
    return found


if __name__ == "__main__":
    if "--check" not in sys.argv:
        print(for_claude())
    else:
        found = gaps(for_claude())
        print("\n".join(found) or "No gaps.")
        sys.exit(1 if found else 0)
