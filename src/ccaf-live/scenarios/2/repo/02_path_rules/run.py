"""
S2.2 · Path rules: conventions that load only for the files they are about
Scenario 2 · Code Generation with Claude Code

WHAT THE EXAM TESTS
  - .claude/rules/*.md splits conventions by topic. A rule with `paths:` in its frontmatter loads only when Claude
    works with a matching file. A rule without it loads in every session.
  - Choose by where the files are: one folder can have its own CLAUDE.md; a file type spread over many folders
    (tests next to the code) needs a glob such as **/*.test.tsx.

EXAM TRAP
  A CLAUDE.md in every folder, or one big CLAUDE.md that leaves Claude to work out which section applies. A skill is
  wrong too: it has to be called or chosen, while a path rule loads by itself.

RUN
  python 02_path_rules/run.py     reads the real rules in 02_path_rules/.claude/rules. No key needed.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config_reader  # noqa: E402 - found through the line above

HERE = Path(__file__).resolve().parent
OPENED = ["README.md", "src/components/ParcelCard.tsx", "src/components/ParcelCard.test.tsx",
          "src/api/orders.ts", "src/api/orders.test.ts", "scripts/backfill.test.ts"]  # what Claude reads, in order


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


def main() -> None:
    # Step 1: Read every rule file, one topic per file. `paths` is the only field Claude Code reads from a rule.
    # Subfolders such as .claude/rules/frontend/ are found too.
    rules = [read_rule(p) for p in sorted((HERE / ".claude" / "rules").rglob("*.md"))]
    for rule in rules:
        print(f"[1] {rule['name']:<13}{', '.join(rule['paths']) or '(no paths)'}")

    # Step 2: A rule without paths is in context from the start of every session, like CLAUDE.md. Keep that for
    # rules that hold everywhere.
    always = [r for r in rules if not r["paths"]]
    print(f"\n[2] at launch: {', '.join(r['name'] for r in always)}")

    print("\nClaude opens")
    in_context = [r["name"] for r in always]
    for path in OPENED:
        # Step 3: Match the opened file against each rule's patterns. One file can match several rules:
        # a test of an API handler gets the API rules and the test rules.
        hits = [r["name"] for r in rules if any(matches(p, path) for g in r["paths"] for p in expand(g))]
        print(f"[3] {path}\n      matches {', '.join(hits) or 'nothing'}")

        # Step 4: Load what isn't in the conversation yet. Nobody has to ask for it, and it arrives when Claude
        # touches the file, just before the rule is needed.
        new = [name for name in hits if name not in in_context]
        in_context += new
        if new:
            print(f"[4]   loads {', '.join(new)}")

    # Step 5: Why not a CLAUDE.md per folder? Tests sit next to the code, so the same test rules would need one
    # copy in each of these folders, and one more for every new folder. Count them.
    folders = {str(Path(p).parent.as_posix()) for p in OPENED if matches("**/*.test.*", p)}
    print(f"\n[5] test rules as folder CLAUDE.md files: {len(folders)} copies\n      as one path rule: 1 file")
    print(f"      a session that only edits README.md carries\n      about {sum(r['tokens'] for r in always)} of "
          f"{sum(r['tokens'] for r in rules)} rule tokens")

    # Step 6: Check a draft before you commit it. Claude Code ignores a field it doesn't know, without an error,
    # so a rule with `globs:` (the name another tool uses) has no paths and loads in every session.
    draft = read_rule(HERE / "drafts" / "terraform.md")
    unknown = [field for field in draft["fields"] if field != "paths"]
    print(f"\n[6] drafts/{draft['name']}: unknown field {', '.join(unknown)}")
    print(f"      without paths it would load {'only for matching files' if draft['paths'] else 'in every session'}")


if __name__ == "__main__":
    main()
