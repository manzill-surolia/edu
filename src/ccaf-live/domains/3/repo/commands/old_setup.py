"""
The set-up before: the same commands, each with one mistake.

Made from today's files, so a run shows what one change does.
  - One line of frontmatter less, or another folder.
  - No Claude Code session reads it.
"""

from __future__ import annotations

from claude_code.files import split_frontmatter

COMMAND = ".claude/commands/summarize-pr.md"
SCAN = ".claude/skills/codebase-scan/SKILL.md"
IMPORTS = ".claude/skills/refactor-imports/SKILL.md"
MIGRATION = ".claude/commands/new-migration.md"


def without(text: str, *fields: str) -> str:
    """A command file without these lines of its frontmatter."""
    return "".join(line for line in text.splitlines(keepends=True) if line.partition(":")[0] not in fields)


def set_up(repo: dict[str, str]) -> tuple[dict, dict]:
    """(what is in git, what is in the home folders)"""
    # There was no /new-migration yet.
    old = {place: text for place, text in repo.items() if place not in (COMMAND, MIGRATION)}
    # WRONG: a command that everybody needs, in one person's home folder.
    homes = {"nadia": {"~/" + COMMAND: repo[COMMAND]}}
    # WRONG: a skill that reads many files works in the conversation
    # of whoever types it.
    old[SCAN] = without(repo[SCAN], "context", "agent")

    #   Good practice: name a tool a skill must never use under disallowed-tools; allowed-tools only lets the listed tools run without asking, and every other tool stays.

    #   Bad practice: relying on allowed-tools: Edit and a "don't delete" line, as this old set-up does: every other tool stays, and in accept-edits mode rm still runs.

    # Step 4:

    old[IMPORTS] = without(repo[IMPORTS], "disallowed-tools")
    return old, homes


def text_in_claude_md(repo: dict[str, str]) -> dict[str, str]:
    """The first repair: the text of all four commands goes into the CLAUDE.md that everybody has."""
    jobs = "\n".join(split_frontmatter(repo[place])[1] for place in (COMMAND, MIGRATION, SCAN, IMPORTS))
    # WRONG: every session carries all of it, and it still makes no command.
    #   - A slash only finds files.
    return set_up(repo)[0] | {"CLAUDE.md": repo["CLAUDE.md"] + "\n" + jobs}
