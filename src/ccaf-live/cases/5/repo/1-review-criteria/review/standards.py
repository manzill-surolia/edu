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

# for_claude(): .claude/CLAUDE.md as the model gets it, one text without the notes for people and with CONVENTIONS.md put in.
#   def for_claude(...)     makes a function with this name; main() in
#                           evals/compare.py and the code at the end
#                           of this file call it; it calls itself
#                           for the @ line
#   path: Path = STANDARDS  input: the file to read; when it is left
#                           out, .claude/CLAUDE.md
#   -> str                  returns the text: "# Code review standards ..."
def for_claude(path: Path = STANDARDS) -> str:
    # Step 3:

    # If the file is missing (path.is_file() is False), sys.exit() stops the program with a message: no review without the standards.
    if not path.is_file():
        sys.exit(f"The review standards are not complete: {path.name} is missing. No review without them.")

    # re.split() cuts the text at the ``` code examples and keeps them: the even parts are the text between, the odd parts the examples.
    #   r"(^```.*?^```$)"    a code example; ( ) keep it in the list
    #   path.read_text(...)  the file's text
    #   re.S                 lets . match a line break too
    #   re.M                 lets ^ and $ match at every line
    #   re.S | re.M          both at once
    parts = re.split(r"(^```.*?^```$)", path.read_text(encoding="utf-8"), flags=re.S | re.M)

    # Only the text between the code examples is changed: range(0, len(parts), 2) gives the even places 0, 2, 4 ..., so the examples stay as they are.
    for i in range(0, len(parts), 2):
        # re.sub() takes out the <!-- --> notes for people, such as the file's header and its Step comment: the model needs the rules only.
        parts[i] = re.sub(r"<!--.*?-->\n?", "", parts[i], flags=re.S)

        # re.sub() replaces the line @../CONVENTIONS.md by that file's text, read by for_claude() itself, as Claude Code follows an @ line.
        #   r"^@(\S+)$"                    a line that is @ and a file name
        #   lambda line: ...               a small function for each match
        #   line[1]                        the name: "../CONVENTIONS.md"
        #   for_claude(path.parent / ...)  that file's text, read alike
        parts[i] = re.sub(r"^@(\S+)$", lambda line: for_claude(path.parent / line[1]), parts[i], flags=re.M)

    # We join the parts again and strip() the blank lines at the ends: the one text that build_command() passes in with --append-system-prompt.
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


#   Good practice: Build review rules from the comments your team actually dismissed, most common first: the model can't know what your team accepts unless you tell it.

#   Bad practice: Writing rules from a guess adds rules nobody needs and misses the patterns people wave away most, like error handling the middleware already does.

# dismissed(): counts the old review comments people dismissed, per pattern, most often first.
#   def dismissed(...)    makes a function with this name; gaps() and
#                         main() in evals/compare.py call it
#   comments: list[dict]  input: the old comments of history(),
#                         {"pattern": "express_middleware", ...}
#   -> dict[str, int]     returns pattern -> count:
#                         {"express_middleware": 3, ...}
def dismissed(comments: list[dict]) -> dict[str, int]:
    # Step 1:

    # counts starts as an empty dict: pattern name -> how many times it was dismissed.
    counts: dict[str, int] = {}

    # We go through the old comments one by one.
    for item in comments:
        # Only comments with the outcome "dismissed" count: the "fixed" ones were real bugs, which the review must keep finding; each adds one to its pattern.
        #   counts.get(item["pattern"], 0)  the count so far, or 0
        #   ... + 1                         one more
        if item["outcome"] == "dismissed":
            counts[item["pattern"]] = counts.get(item["pattern"], 0) + 1

    # sorted() orders the pairs (pattern, count) by count, highest first, into the list ordered.
    #   counts.items()       the pairs: ("express_middleware", 3), ...
    #   key=lambda one: ...  what to sort by, for each pair one
    #   -one[1]              minus the count, so the highest comes first
    ordered = sorted(counts.items(), key=lambda one: -one[1])

    # We return the pairs as a dict again with dict(), which keeps their order.
    return dict(ordered)


# gaps(): lists what the standards leave open, where the model would have to guess, one line per gap.
#   def gaps(...)  makes a function with this name; main() in
#                  evals/compare.py and --check below call it
#   text: str      input: the standards, as for_claude() gives them
#   -> list[str]   returns one line per gap: "style: no code example";
#                  [] when there are none
def gaps(text: str) -> list[str]:
    # rules() cuts the standards into their ## parts and ### rules: {part: {name: its text}}.
    parts = rules(text)

    # report is the "Always report" part (REPORT), or an empty dict when it is missing (get() with a default {}).
    report = parts.get(REPORT, {})

    # We start an empty dict, leave_out, for the rules of both LEAVE_OUT parts: name -> text.
    leave_out = {}

    # We go through the two LEAVE_OUT parts, "Depends on the place" and "Never report".
    for part in LEAVE_OUT:
        # We take the rules of this part, or an empty dict when the part is missing (get() with a default {}).
        part_rules = parts.get(part, {})

        # We go through its rules: name is the ### heading, body its text.
        for name, body in part_rules.items():
            # We put the rule into leave_out under its name.
            leave_out[name] = body

    #   Good practice: Define in the prompt every category your JSON schema allows: the schema fixes the names the model may answer with, not what each one means.

    #   Bad practice: A schema category the standards never define leaves the model to guess what it covers, as vague as "potential issue".

    # Step 4:

    # We start the list found, one line per gap.
    found = []

    # We go through every category the schema allows (categories() reads them from the schema).
    for name in categories():
        # The mistake would be a category with no rule under "Always report": the model would guess what it covers, so it gets a line.
        if name not in report:
            found.append(f"{name}: a category in the schema, but not defined")

    # The other way round: we go through every rule under "Always report".
    for name in report:
        # A rule the schema doesn't list (categories() reads it again) could never be reported, so it gets a line.
        if name not in categories():
            found.append(f"{name}: defined, but not a category in the schema")

    # history() reads the old review comments from evals/history.json.
    comments = history()

    # dismissed() counts the patterns people waved away, most often first.
    dismissed_patterns = dismissed(comments)

    # We go through those patterns.
    for name in dismissed_patterns:
        # A pattern people dismiss needs a rule under "Depends on the place" or "Never report", else it gets a line.
        if name not in leave_out:
            found.append(f"{name}: people dismiss it, but no rule leaves it out")

    # We merge the two dicts of rules into one (`report | leave_out`).
    all_rules = report | leave_out

    # We go through every rule: name is its heading, body its text.
    for name, body in all_rules.items():
        # A rule needs a code example, a ``` block, so the model can see on which side a line falls; without one it gets a line.
        if "```" not in body:
            found.append(f"{name}: no code example")

    # We return the list: empty means no gaps; python -m review.standards --check exits with 1 when there are any.
    return found


if __name__ == "__main__":
    if "--check" not in sys.argv:
        print(for_claude())
    else:
        found = gaps(for_claude())
        print("\n".join(found) or "No gaps.")
        sys.exit(1 if found else 0)
