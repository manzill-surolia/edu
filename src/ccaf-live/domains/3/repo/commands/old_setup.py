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


# set_up(): builds the set-up before: today's commands, one mistake each.
#   def set_up(...)       makes a function with this name
#   repo: dict[str, str]  input: today's files in git, {path: text}
#   -> tuple[dict, dict]  returns two dicts: what is in git, and what
#                         is in the home folders
def set_up(repo: dict[str, str]) -> tuple[dict, dict]:
    # We start the old set-up (old) as an empty dict, which the loop below fills with today's files, path -> text.
    old = {}

    # We go through today's files, one path (place) and its text at a time.
    #   repo.items()            the pairs: each file's path and its text
    #   for place, text in ...  takes each pair apart into two names
    for place, text in repo.items():
        # If the path is COMMAND or MIGRATION, we skip it (continue): there was no /new-migration yet, and /summarize-pr was not in git.
        if place in (COMMAND, MIGRATION):
            continue

        # We put every other file into the old set-up (old) unchanged, under the same path.
        old[place] = text

    # WRONG: a command that everybody needs, in one person's home folder.
    #   {"nadia": {...}}  a dict in a dict: a person -> her home's files
    #   "~/" + COMMAND    the same path, under her home: "~/.claude/..."
    #   repo[COMMAND]     the command's text, as it is in git today
    homes = {"nadia": {"~/" + COMMAND: repo[COMMAND]}}

    # WRONG: a skill that reads many files works in the conversation of whoever types it.
    #   repo[SCAN]       today's SKILL.md of /codebase-scan
    #   without(...)     that text without two lines of its frontmatter:
    #                    context: fork and agent: Explore
    #   old[SCAN] = ...  stores it in the old set-up, under the same path
    old[SCAN] = without(repo[SCAN], "context", "agent")

    #   Good practice: name a tool a skill must never use under disallowed-tools; allowed-tools only lets the listed tools run without asking, and every other tool stays.

    #   Bad practice: relying on allowed-tools: Edit and a "don't delete" line, as this old set-up does: every other tool stays, and in accept-edits mode rm still runs.

    # Step 4:

    # WRONG: /refactor-imports loses its disallowed-tools line, so only allowed-tools: Edit and a sentence in its text are left.
    #   repo[IMPORTS]       today's SKILL.md of /refactor-imports
    #   without(...)        that text without its disallowed-tools line
    #   old[IMPORTS] = ...  stores it in the old set-up, under the same path
    old[IMPORTS] = without(repo[IMPORTS], "disallowed-tools")

    # We return both dicts: the old files in git, and the home folders (return A, B gives back two values).
    return old, homes


def text_in_claude_md(repo: dict[str, str]) -> dict[str, str]:
    """The first repair: the text of all four commands goes into the CLAUDE.md that everybody has."""
    jobs = "\n".join(split_frontmatter(repo[place])[1] for place in (COMMAND, MIGRATION, SCAN, IMPORTS))
    # WRONG: every session carries all of it, and it still makes no command.
    #   - A slash only finds files.
    return set_up(repo)[0] | {"CLAUDE.md": repo["CLAUDE.md"] + "\n" + jobs}
