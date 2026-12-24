"""
D3.3 · The set-up before: one long CLAUDE.md, and the quick repairs that change nothing

It is made from the rules of today, so that a run compares the same text in another place. No session of Claude Code reads
it. (memory/old_setup.py is about another mistake: there, some developers miss a standard. Here everybody has them all.)
"""

from __future__ import annotations

from claude_code.files import is_rule, split_frontmatter

CLAUDE_MD = ".claude/CLAUDE.md"


def one_long_file(now: dict[str, str]) -> dict[str, str]:
    rules = [name for name in now if is_rule(name)]
    # Step 1: WRONG: components, tests, API, queries and Terraform are parts of one CLAUDE.md. It reaches everybody, but
    # it loads at the start of every session, and nothing in it says which part is for the file that Claude opens.
    parts = [split_frontmatter(now[name])[1] for name in rules]
    return {name: text for name, text in now.items() if name not in rules} | {CLAUDE_MD: "\n".join([now[CLAUDE_MD], *parts])}


def quick_repairs(now: dict[str, str]) -> dict[str, dict]:
    """Each has a file per area in .claude/rules/, and one mistake."""
    rules = {name: text for name, text in now.items() if is_rule(name)}
    # Step 2: WRONG, all three: only `paths` makes a rule wait. Without it, the rule loads at the start like a CLAUDE.md.
    # Claude Code ignores a field with another name and reports nothing. An import loads the file at the start, whatever
    # its paths say. (Nobody has to import a rule: Claude Code finds every .md file in .claude/rules/ by itself.)
    return {
        "without paths": now | {name: split_frontmatter(text)[1] for name, text in rules.items()},
        "globs: instead of paths:": now | {name: text.replace("\npaths:", "\nglobs:") for name, text in rules.items()},
        "paths, and an @import": now | {"CLAUDE.md": now["CLAUDE.md"] + "".join(f"\n@{name}" for name in rules) + "\n"},
    }


def with_a_copy(moved: dict[str, str], before: dict[str, str]) -> dict[str, str]:
    """The rule is new, and its text also stays in CLAUDE.md, "until we know that the rule works"."""
    # Step 5: WRONG: nobody can find out whether the rule works. Its pattern can match nothing at all, and every file
    # still has the standards, from CLAUDE.md. And when the pattern is right, a session carries the text twice.
    return moved | {CLAUDE_MD: before[CLAUDE_MD]}
