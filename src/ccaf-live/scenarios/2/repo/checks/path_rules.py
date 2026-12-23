"""
S2.2 · Path rules: load conventions only for matching files
Domain 3 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - .claude/rules/*.md splits conventions by topic, one file each.
  - A rule with paths: in its frontmatter loads only when Claude works
    with a matching file. A rule without it loads in every session, like
    CLAUDE.md.
  - Choose by where the files are: one folder can have its own
    CLAUDE.md; a file type spread over many folders needs a glob such as
    **/*.test.tsx.

KEY IDEAS
  - Nobody has to remember a path rule. The file that Claude opens
    brings it in.
  - Distractor: "a CLAUDE.md in every folder that has tests". Wrong:
    many copies of the same text, and the next new folder has none.
  - Distractor: "one root CLAUDE.md with a heading per area". Wrong: all
    of it loads every time, and Claude has to work out which part
    applies.
  - Distractor: "a skill with the test conventions". Wrong: you call a
    skill, or Claude chooses it. A path rule loads by itself.

RUN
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
    """The forms in the Claude Code docs: ** crosses folders, * doesn't, and a pattern without a slash
    (*.md) matches in every folder. Patterns start from the folder that holds .claude/."""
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
    # Step 2: A rule without paths is in context from the start of every session, like CLAUDE.md. Keep that for
    # rules that hold everywhere, such as security.md.
    return [r for r in rules if not r["paths"]]


def matching(rules: list[dict], path: str) -> list[str]:
    # Step 3: Match the opened file against each rule's patterns. One file can match several rules: a test of an
    # API handler gets the API rules and the test rules.
    return [r["name"] for r in rules if any(matches(p, path) for glob in r["paths"] for p in expand(glob))]


def load_for_file(rules: list[dict], path: str, in_context: list[str]) -> list[str]:
    # Step 4: Load what isn't in the conversation yet. Nobody has to ask for it, and it arrives when Claude touches
    # the file, just before the rule is needed.
    new = [name for name in matching(rules, path) if name not in in_context]
    in_context += new
    return new


def folders_with_tests() -> list[str]:
    # Step 5: Why not a CLAUDE.md per folder? Tests sit next to the code, so the same test rules would need one
    # copy in each of these folders, and one more for every new folder.
    found = [p.relative_to(PROJECT) for p in (PROJECT / "src").rglob("*.*")]
    return sorted({p.parent.as_posix() for p in found if matches("**/*.test.*", p.as_posix())})


def ignored_fields(rule: dict) -> list[str]:
    # Step 6: Check a draft before you commit it. Claude Code ignores a field it doesn't know, without an error, so a
    # rule with `globs:` (the name another tool uses) has no paths and loads in every session.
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
