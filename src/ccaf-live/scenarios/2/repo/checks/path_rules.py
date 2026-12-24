"""
Path rules: which rule in .claude/rules/ loads for which file.

It reads the real rules and matches their paths as Claude Code does.
  - A rule without paths loads at launch, like CLAUDE.md.
  - A rule with paths loads when Claude opens a matching file.

Run:
  python -m checks.path_rules   reads the real rules in .claude/rules/,
                                never calls Claude
"""

from __future__ import annotations

import re
from pathlib import Path

from checks import config_reader
from checks.config_reader import PROJECT


def expand(pattern: str) -> list[str]:
    """src/*.{ts,tsx} means src/*.ts and src/*.tsx."""
    group = re.search(r"\{([^{}]*)\}", pattern)
    if not group:
        return [pattern]
    return [p for part in group[1].split(",") for p in expand(pattern[:group.start()] + part + pattern[group.end():])]


def matches(pattern: str, path: str) -> bool:
    """The forms in the Claude Code docs: ** crosses folders, * doesn't.

    A pattern without a slash (*.md) matches in every folder.
    Patterns start from the folder that holds .claude/.
    """
    if "/" not in pattern:
        pattern = "**/" + pattern
    regex = "".join({"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}.get(part, re.escape(part))
                    for part in re.split(r"(\*\*/|\*\*|\*|\?)", pattern.lstrip("/")))
    return re.fullmatch(regex, path) is not None


def read_rule(path: Path) -> dict:
    fields, body = config_reader.read(path)
    paths = fields.get("paths") or []
    if isinstance(paths, str):  # a comma-separated string is allowed too
        paths = [p.strip() for p in paths.split(",")]
    return {"name": path.name, "paths": paths, "body": body, "fields": fields, "tokens": config_reader.tokens(body)}


def read_rules() -> list[dict]:
    """Every rule of the project. Subfolders such as .claude/rules/frontend/ are found too."""
    return [read_rule(p) for p in sorted((PROJECT / ".claude" / "rules").rglob("*.md"))]


#   Good practice: leave paths off a rule only when it holds for every file, because a rule without paths loads into every session and costs context from the first message.

#   Bad practice: writing topic rules, such as React or API conventions, without paths: they load even in a session that only edits a README.

# We define at_launch(): it returns the rules that load at the start of every session, as a list of dicts.
def at_launch(rules: list[dict]) -> list[dict]:
    # Step 2:

    # We keep every rule whose paths list is empty (not r["paths"]): such a rule loads at launch (the brackets are a short for loop).
    return [r for r in rules if not r["paths"]]


#   Good practice: write each path rule so it still makes sense next to the others, because one file can match several rules and the model gets all of them together.

#   Bad practice: writing two rules that both match the same test files but give opposite advice: the model receives both and has to pick one, and may pick the wrong one.

# We define matching(): it returns the names of all the rules whose paths match one file's path.
def matching(rules: list[dict], path: str) -> list[str]:
    # Step 3:

    # For each rule, expand(glob) turns each glob with {a,b} into plain patterns; if matches(p, path) is True for any() of them, we keep that rule's name (the brackets are a short for loop).
    return [r["name"] for r in rules if any(matches(p, path) for glob in r["paths"] for p in expand(glob))]


#   Good practice: scope topic rules to the files they are about, so the model gets each one just when it opens a matching file, not in every session.

#   Bad practice: packing every topic into the root CLAUDE.md: all of it loads before the first message, and most of the context is rules the task at hand never uses.

# We define load_for_file(): when a file is opened, it returns the matching rules that are not in the conversation yet, and adds them to in_context.
def load_for_file(rules: list[dict], path: str, in_context: list[str]) -> list[str]:
    # Step 4:

    # From the rules that matching(rules, path) finds, we keep only those not already in in_context (the brackets are a short for loop).
    new = [name for name in matching(rules, path) if name not in in_context]

    # The new rules join the conversation (+= adds them to the in_context list the caller passed in), so the next file that matches them loads nothing more.
    in_context += new

    # We return only the rules this file brought in.
    return new


#   Good practice: use one path rule with a glob for files spread across many folders, instead of copying the same rules into each folder's CLAUDE.md.

#   Bad practice: keeping a CLAUDE.md per test folder: the copies drift apart, and a new folder with tests gets no test rules until someone remembers.

# We define folders_with_tests(): it returns the folders under src/ that hold test files, as text paths.
def folders_with_tests() -> list[str]:
    # Step 5:

    # rglob("*.*") finds every file with a dot in its name under src/, in every subfolder; relative_to(PROJECT) makes each path start at the project's root.
    found = [p.relative_to(PROJECT) for p in (PROJECT / "src").rglob("*.*")]

    # We take the folder (p.parent) of each file that the test glob **/*.test.* matches; the set {…} keeps each folder once, and sorted() puts them in order.
    return sorted({p.parent.as_posix() for p in found if matches("**/*.test.*", p.as_posix())})


#   Good practice: check a new rule's frontmatter before you commit it, because Claude Code reads only the paths field and silently ignores any other.

#   Bad practice: copying a rule from another tool with its globs: field: Claude Code ignores that field with no error, so the rule loads in every session, not only for its files.

# We define ignored_fields(): it returns the frontmatter fields of one rule that Claude Code ignores.
def ignored_fields(rule: dict) -> list[str]:
    # Step 6:

    # We keep every field name in the rule's frontmatter except "paths", the only one Claude Code reads (the brackets are a short for loop).
    return [field for field in rule["fields"] if field != "paths"]


def main() -> None:
    from demo.config_session import DRAFT_RULE, OPENED
    from explain import explained

    say = explained({
        1: "Each file in .claude/rules covers one topic. Its paths say which files it is for: a folder, or one kind of file.",
        2: "A rule without paths is there from the start of every session. That fits only what holds everywhere.",
        3: "Claude Code compares each file Claude opens with the paths. One file can match several rules, or none.",
        4: "The matching rule arrives by itself, just before Claude needs it. If it is already there, it isn't loaded again.",
        5: "A CLAUDE.md in each folder would mean copies of the same test rules, and a new folder would start without them.",
        6: "Check a draft before you commit it: Claude Code ignores a field it doesn't know and gives no error.",
    })
    rules = read_rules()
    for rule in rules:
        say(f"[1] {rule['name']:<13}{', '.join(rule['paths']) or '(no paths)'}")
    always = at_launch(rules)
    say(f"\n[2] at launch: {', '.join(r['name'] for r in always)}")

    print("\nClaude opens")
    in_context = [r["name"] for r in always]
    for path in OPENED:
        say(f"[3] {path}\n      matches {', '.join(matching(rules, path)) or 'nothing'}")
        if new := load_for_file(rules, path, in_context):
            say(f"[4]   loads {', '.join(new)}")

    folders = folders_with_tests()
    say(f"\n[5] tests are in {', '.join(folders)}")
    print(f"      as folder CLAUDE.md files: {len(folders)} copies\n      as one path rule: 1 file")
    print(f"      a session that only edits README.md carries\n      about {sum(r['tokens'] for r in always)} of "
          f"{sum(r['tokens'] for r in rules)} rule tokens")

    draft = read_rule(DRAFT_RULE)
    say(f"\n[6] {DRAFT_RULE.relative_to(PROJECT).as_posix()}: unknown field {', '.join(ignored_fields(draft))}")
    print(f"      without paths it would load {'only for matching files' if draft['paths'] else 'in every session'}")


if __name__ == "__main__":
    main()
