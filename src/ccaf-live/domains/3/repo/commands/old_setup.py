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
    # Step 4: Don't count on allowed-tools in skill frontmatter to restrict tool access: it grants a tool, it never takes one away.
    #
    #   Before, /refactor-imports had only `allowed-tools: Edit` in its frontmatter (the settings between the --- lines at the top of SKILL.md), and its text said "Don't move or delete a file". allowed-tools only saves the permission question for Edit: every other tool is still there and goes by your permission mode. In Kofi's accept-edits mode, `rm src/api/middleware/error_reply.py` runs, and ErrorReply is in no file any more. A line in the text is a request, not a limit, so neither can prevent destructive actions.
    #
    #   Good practice: name a tool a skill must never use under disallowed-tools; allowed-tools only lets the listed tools run without asking, and every other tool stays.
    #   Bad practice: relying on allowed-tools: Edit and a "don't delete" line, as this old set-up does: every other tool stays, and in accept-edits mode rm still runs.
    #
    #   There is no fix in this step: it keeps the mistake so the run can show it, and Step 7 locks the tools away. set_up(repo) builds the old set-up, with without(text, "disallowed-tools").
    # without(text, *fields) drops the disallowed-tools line from today's SKILL.md, so only allowed-tools: Edit is left.
    old[IMPORTS] = without(repo[IMPORTS], "disallowed-tools")
    return old, homes


def text_in_claude_md(repo: dict[str, str]) -> dict[str, str]:
    """The first repair: the text of all four commands goes into the CLAUDE.md that everybody has."""
    jobs = "\n".join(split_frontmatter(repo[place])[1] for place in (COMMAND, MIGRATION, SCAN, IMPORTS))
    # WRONG: every session carries all of it, and it still makes no command.
    #   - A slash only finds files.
    return set_up(repo)[0] | {"CLAUDE.md": repo["CLAUDE.md"] + "\n" + jobs}
