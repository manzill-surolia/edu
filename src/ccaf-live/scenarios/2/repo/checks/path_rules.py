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


def at_launch(rules: list[dict]) -> list[dict]:
    # Step 2: Find the rules without conditional rule activation: with no paths, they load at launch, like CLAUDE.md.
    #
    #   security.md has no paths on purpose: "Never log a customer's address or phone number" holds for every file, so it is in context from the first message of every session, as the project's CLAUDE.md configurations are. Every rule written that way costs its tokens even in a session that only edits README.md.
    #
    #   Good practice: leave paths off a rule only when it holds for every file, because a rule without paths loads into every session and costs context from the first message.
    #   Bad practice: writing topic rules, such as React or API conventions, without paths: they load even in a session that only edits a README.
    #
    #   So only rules that hold everywhere go without paths, and the run lists them with their cost: at_launch(rules) keeps each rule whose paths are empty.
    # read_rule(path) gives an empty paths list to a rule with no paths field, so it is one of these.
    return [r for r in rules if not r["paths"]]


def matching(rules: list[dict], path: str) -> list[str]:
    # Step 3: Match the opened file against every glob, as path-scoped rules load only when editing matching files.
    #
    #   When Claude opens src/api/orders.test.ts, two rules fit: api.md, because the file is under src/api/, and testing.md, because it is a test. Both apply. src/api/orders.ts matches only api.md, and README.md matches none, so it brings no rule at all.
    #
    #   Good practice: write each path rule so it still makes sense next to the others, because one file can match several rules and Claude gets all of them together.
    #   Bad practice: writing two rules that both match the same test files but give opposite advice: Claude receives both and has to pick one, and may pick the wrong one.
    #
    #   So every pattern of every rule is tried against the file's path: matching(rules, path) returns the name of each rule that fits.
    # expand(glob) turns src/web/**/*.{ts,tsx} into one pattern per ending, and matches(pattern, path) tries each one on the file.
    return [r["name"] for r in rules if any(matches(p, path) for glob in r["paths"] for p in expand(glob))]


def load_for_file(rules: list[dict], path: str, in_context: list[str]) -> list[str]:
    # Step 4: Load each matching rule once, when its file is opened, reducing irrelevant context and token usage.
    #
    #   Nobody asks for a rule: the moment Claude opens src/web/ParcelCard.tsx, Claude Code adds react.md, just before it is needed. The next test file doesn't bring testing.md again, because it is already in the conversation and stays there for the rest of the session.
    #
    #   Good practice: scope topic rules to the files they are about, so Claude gets each one just when it opens a matching file, not in every session.
    #   Bad practice: packing every topic into the root CLAUDE.md: all of it loads before the first message, and most of the context is rules the task at hand never uses.
    #
    #   So only the matching rules that aren't in the conversation yet are added, and noted in in_context: load_for_file(rules, path, in_context).
    # matching(rules, path) gives every rule that fits the file; a name already in in_context is left out.
    new = [name for name in matching(rules, path) if name not in in_context]
    # The new rules join the conversation, so the next file that matches them loads nothing more.
    in_context += new
    return new


def folders_with_tests() -> list[str]:
    # Step 5: Prefer a path rule over subdirectory CLAUDE.md files for test files spread across the codebase.
    #
    #   Parcelo has tests in three folders under src/. With a CLAUDE.md in each, every one would hold a copy of the same test rules, and a new folder with tests would start with none until someone remembered. One glob in testing.md covers them all, today's folders and tomorrow's.
    #
    #   Good practice: use one path rule with a glob for files spread across many folders, instead of copying the same rules into each folder's CLAUDE.md.
    #   Bad practice: keeping a CLAUDE.md per test folder: the copies drift apart, and a new folder with tests gets no test rules until someone remembers.
    #
    #   So the run lists every folder that holds a test, one copy each for a CLAUDE.md per folder, by testing every file under src/ with matches(pattern, path): folders_with_tests().
    # Every file under src/, as a path from the project's root, the form a rule's glob is written in.
    found = [p.relative_to(PROJECT) for p in (PROJECT / "src").rglob("*.*")]
    # The folder of each file that the test glob **/*.test.* matches, each folder once, in order.
    return sorted({p.parent.as_posix() for p in found if matches("**/*.test.*", p.as_posix())})


def ignored_fields(rule: dict) -> list[str]:
    # Step 6: Check a draft's YAML frontmatter path scoping: Claude Code reads paths and ignores any other field.
    #
    #   demo/draft-rules/jobs.md was written with globs:, the name another tool uses. Claude Code ignores a field it doesn't know, without an error, so this rule has no paths at all and would load in every session instead of only for src/jobs/.
    #
    #   Good practice: check a new rule's frontmatter before you commit it, because Claude Code reads only the paths field and silently ignores any other.
    #   Bad practice: copying a rule from another tool with its globs: field: Claude Code ignores that field with no error, so the rule loads in every session, not only for its files.
    #
    #   So before a rule is committed, every field other than paths is listed as one Claude Code will ignore: ignored_fields(rule).
    # rule["fields"] holds every key that read_rule(path) found in the frontmatter; any key but paths does nothing in Claude Code.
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
