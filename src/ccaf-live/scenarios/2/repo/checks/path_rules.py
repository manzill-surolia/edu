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

# at_launch(): picks the rules that load at the start of every session.
#   def at_launch(...)  makes a function with this name; main() runs it
#   rules: list[dict]   input: every rule, as read_rules() gives them:
#                       {"name": "security.md", "paths": [], ...}
#   -> list[dict]       returns the rules without paths: security.md
def at_launch(rules: list[dict]) -> list[dict]:
    # Step 2:

    # We start an empty list for the rules that load at launch.
    always = []

    # We go through the rules one at a time, in their order.
    for r in rules:
        # If the rule's paths list is empty (not r["paths"] is True), it loads at launch, so append() adds it.
        if not r["paths"]:
            always.append(r)

    # We return the rules that load at launch.
    return always


#   Good practice: write each path rule so it still makes sense next to the others, because one file can match several rules and the model gets all of them together.

#   Bad practice: writing two rules that both match the same test files but give opposite advice: the model receives both and has to pick one, and may pick the wrong one.

# matching(): names every rule whose paths match one file.
#   def matching(...)  makes a function with this name; main() and
#                      load_for_file() run it
#   rules: list[dict]  input: every rule, as read_rules() gives them
#   path: str          input: the file, "src/web/ParcelCard.test.tsx"
#   -> list[str]       returns the names: ["react.md", "testing.md"]
def matching(rules: list[dict], path: str) -> list[str]:
    # Step 3:

    # We start an empty list for the names of the rules that match.
    names = []

    # We go through the rules one at a time, in their order.
    for r in rules:
        # We start with matched as False: no pattern of this rule has matched the file yet.
        matched = False

        # We go through the rule's globs, such as "src/web/**/*.{ts,tsx}".
        for glob in r["paths"]:
            # expand(glob) turns a glob with {a,b} into plain patterns, and we go through them one at a time.
            for p in expand(glob):
                # If matches(p, path) says the pattern matches the file, we set matched to True.
                if matches(p, path):
                    matched = True

                    # One match is enough for the rule to load, so break stops looking at this glob's other patterns.
                    break

            # If a pattern matched, break stops looking at the rule's other globs too.
            if matched:
                break

        # If a pattern matched, the rule loads for this file, so append() adds the rule's name.
        if matched:
            names.append(r["name"])

    # We return the names of the rules that match.
    return names


#   Good practice: scope topic rules to the files they are about, so the model gets each one just when it opens a matching file, not in every session.

#   Bad practice: packing every topic into the root CLAUDE.md: all of it loads before the first message, and most of the context is rules the task at hand never uses.

# load_for_file(): when the model opens a file, loads the matching rules that are not in the conversation yet.
#   def load_for_file(...)  makes a function with this name; main() runs
#                           it for each file in OPENED
#   rules: list[dict]       input: every rule, as read_rules() gives them
#   path: str               input: the file, "src/web/ParcelCard.tsx"
#   in_context: list[str]   input: the rules loaded so far: ["security.md"];
#                           it gets the new ones added
#   -> list[str]            returns the rules this file brought in:
#                           ["react.md"]
def load_for_file(rules: list[dict], path: str, in_context: list[str]) -> list[str]:
    # Step 4:

    # We start an empty list for the rules this file brings in.
    new = []

    # We go through the names of the rules that matching(rules, path) finds for this file.
    for name in matching(rules, path):
        # If the rule is not in in_context yet, append() adds it to new; one already loaded is not loaded again.
        if name not in in_context:
            new.append(name)

    # The new rules join the conversation (+= adds them to the in_context list the caller passed in), so the next file that matches them loads nothing more.
    in_context += new

    # We return only the rules this file brought in.
    return new


#   Good practice: use one path rule with a glob for files spread across many folders, instead of copying the same rules into each folder's CLAUDE.md.

#   Bad practice: keeping a CLAUDE.md per test folder: the copies drift apart, and a new folder with tests gets no test rules until someone remembers.

# folders_with_tests(): finds the folders under src/ that hold test files.
#   def folders_with_tests()  makes a function with this name; main()
#                             runs it
#   -> list[str]              returns the folders, in order:
#                             ["src/api", "src/shared", "src/web"]
def folders_with_tests() -> list[str]:
    # Step 5:

    # We list every file under src/, each path starting at the project's root (the brackets are a short for loop).
    #   (PROJECT / "src")       the folder src/ of this project
    #   .rglob("*.*")           every file with a dot in its name, in
    #                           src/ and every folder below it
    #   p.relative_to(PROJECT)  its path from the project's root:
    #                           src/api/orders.test.ts
    found = [p.relative_to(PROJECT) for p in (PROJECT / "src").rglob("*.*")]

    # We start an empty set for the folders; a set keeps each folder once.
    folders = set()

    # We go through the files one at a time.
    for p in found:
        # We write the file's path as text with forward slashes, as a glob wants it: "src/api/orders.test.ts".
        file_path = p.as_posix()

        # If the test glob **/*.test.* matches the file, add() puts its folder (p.parent), as text, in folders: "src/api".
        if matches("**/*.test.*", file_path):
            folders.add(p.parent.as_posix())

    # We return the folders, put in order by sorted().
    return sorted(folders)


#   Good practice: check a new rule's frontmatter before you commit it, because Claude Code reads only the paths field and silently ignores any other.

#   Bad practice: copying a rule from another tool with its globs: field: Claude Code ignores that field with no error, so the rule loads in every session, not only for its files.

# ignored_fields(): lists the frontmatter fields of one rule that Claude Code ignores.
#   def ignored_fields(...)  makes a function with this name; main() runs
#                            it on the draft rule demo/draft-rules/jobs.md
#   rule: dict               input: one rule, as read_rule() gives it:
#                            {"name": "jobs.md", "fields": {...}, ...}
#   -> list[str]             returns the fields it ignores: ["globs"]
def ignored_fields(rule: dict) -> list[str]:
    # Step 6:

    # We start an empty list for the fields that Claude Code ignores.
    ignored = []

    # We go through the field names of the rule's frontmatter, in their order.
    for field in rule["fields"]:
        # Every field except "paths", the only one Claude Code reads, is ignored, so append() adds it.
        if field != "paths":
            ignored.append(field)

    # We return the ignored fields.
    return ignored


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
