"""
The set-up before: one long CLAUDE.md, and repairs that change nothing.

Made from today's rules, so a run compares the same text in another place.
  - No Claude Code session reads it.
  - Here everybody has every standard, all the time.
  - memory/old_setup.py is the other mistake: some developers miss one.
"""

from __future__ import annotations

from claude_code.files import is_rule, split_frontmatter

CLAUDE_MD = ".claude/CLAUDE.md"


def one_long_file(now: dict[str, str]) -> dict[str, str]:
    rules = [name for name in now if is_rule(name)]

    #   Good practice: keep CLAUDE.md to what holds for every file, and move file-specific standards into path-scoped rules, so the model carries only what applies.

    #   Bad practice: one long CLAUDE.md with every area's standards: a Terraform edit still carries the React test rules, using context on text that doesn't apply.

    # Step 1:

    parts = [split_frontmatter(now[name])[1] for name in rules]
    # The rules leave .claude/rules/, and their texts go at the end of .claude/CLAUDE.md, which loads at the start of every session.
    return {name: text for name, text in now.items() if name not in rules} | {CLAUDE_MD: "\n".join([now[CLAUDE_MD], *parts])}


def quick_repairs(now: dict[str, str]) -> dict[str, dict]:
    """Each has a file per area in .claude/rules/, and one mistake."""
    rules = {name: text for name, text in now.items() if is_rule(name)}

    #   Good practice: scope each rule with a paths: list in its frontmatter and let Claude Code find .claude/rules/ by itself, so the rule loads only for matching files.

    #   Bad practice: leaving paths out, writing globs: instead, or @importing the rule from CLAUDE.md: each way it loads in every session, and nothing warns you.

    # Step 2:

    return {
        # split_frontmatter(text)[1] takes the frontmatter off, so the rule has no paths and loads at the start.
        "without paths": now | {name: split_frontmatter(text)[1] for name, text in rules.items()},
        # The same patterns under globs:, a field Claude Code doesn't read, so no rule has paths either.
        "globs: instead of paths:": now | {name: text.replace("\npaths:", "\nglobs:") for name, text in rules.items()},
        # paths are kept, but CLAUDE.md imports every rule with @, and an import loads with CLAUDE.md, at the start.
        "paths, and an @import": now | {"CLAUDE.md": now["CLAUDE.md"] + "".join(f"\n@{name}" for name in rules) + "\n"},
    }


#   Good practice: delete the text from CLAUDE.md in the same change that moves it into a rule, so a check can show whether the rule really loads.

#   Bad practice: keeping a copy in CLAUDE.md "until the rule works": the copy hides a rule that loads for no file, and with a right rule the model carries the text twice.

def with_a_copy(moved: dict[str, str], before: dict[str, str]) -> dict[str, str]:
    """The rule is new, and its text also stays in CLAUDE.md, "until we know that the rule works"."""
    # Step 5:

    return moved | {CLAUDE_MD: before[CLAUDE_MD]}
