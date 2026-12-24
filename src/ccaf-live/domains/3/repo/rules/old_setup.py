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
    # Step 1: Don't keep every part in one long CLAUDE.md.
    #   Why: it loads in every session, whatever file Claude opens.
    #   - Components, tests, API, queries and Terraform are all in it.
    #   - It reaches everybody, but nothing says which part fits a file.
    parts = [split_frontmatter(now[name])[1] for name in rules]
    return {name: text for name, text in now.items() if name not in rules} | {CLAUDE_MD: "\n".join([now[CLAUDE_MD], *parts])}


def quick_repairs(now: dict[str, str]) -> dict[str, dict]:
    """Each has a file per area in .claude/rules/, and one mistake."""
    rules = {name: text for name, text in now.items() if is_rule(name)}
    # Step 2: Don't drop `paths`, rename it, or @import a rule.
    #   Why: only `paths` makes a rule wait for its files.
    #   - Without it, the rule loads at the start like a CLAUDE.md.
    #   - Claude Code ignores a field with another name, and says nothing.
    #   - An import loads at the start, whatever its paths say. And no
    #     rule needs one: Claude Code finds .claude/rules/*.md by itself.
    return {
        "without paths": now | {name: split_frontmatter(text)[1] for name, text in rules.items()},
        "globs: instead of paths:": now | {name: text.replace("\npaths:", "\nglobs:") for name, text in rules.items()},
        "paths, and an @import": now | {"CLAUDE.md": now["CLAUDE.md"] + "".join(f"\n@{name}" for name in rules) + "\n"},
    }


def with_a_copy(moved: dict[str, str], before: dict[str, str]) -> dict[str, str]:
    """The rule is new, and its text also stays in CLAUDE.md, "until we know that the rule works"."""
    # Step 5: Don't keep the moved part in CLAUDE.md as well.
    #   Why: nobody can then find out whether the rule works.
    #   - A pattern that matches nothing goes unseen: CLAUDE.md has it all.
    #   - When the pattern is right, a session carries the text twice.
    return moved | {CLAUDE_MD: before[CLAUDE_MD]}
