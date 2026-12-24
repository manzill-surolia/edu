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
    # Step 1: Don't keep every part in one long CLAUDE.md: it loads irrelevant context into every session.
    #
    #   Before, the standards for components, tests, the API, queries and Terraform were all parts of one long .claude/CLAUDE.md. It reaches everybody, but nothing in it says which part is for which file: when Claude opens infra/database/main.tf, it still carries the standards for React tests.
    #
    #   Good practice: keep CLAUDE.md to what holds for every file, and move file-specific standards into path-scoped rules, so Claude carries only what applies.
    #   Bad practice: one long CLAUDE.md with every area's standards: a Terraform edit still carries the React test rules, using context on text that doesn't apply.
    #
    #   There is no fix in this step: it rebuilds the old file so the run can count what it costs, and Steps 3 to 7 move each part into a rule. one_long_file(now) builds it from today's rules.
    # split_frontmatter(text)[1] is a rule's text without its frontmatter, so its paths are gone.
    parts = [split_frontmatter(now[name])[1] for name in rules]
    # The rules leave .claude/rules/, and their texts go at the end of .claude/CLAUDE.md, which loads at the start of every session.
    return {name: text for name, text in now.items() if name not in rules} | {CLAUDE_MD: "\n".join([now[CLAUDE_MD], *parts])}


def quick_repairs(now: dict[str, str]) -> dict[str, dict]:
    """Each has a file per area in .claude/rules/, and one mistake."""
    rules = {name: text for name, text in now.items() if is_rule(name)}
    # Step 2: Give each rule YAML frontmatter paths fields with glob patterns: only they make conditional rule activation work.
    #
    #   Three quick repairs put each area into a file of its own in .claude/rules/, and each still loads as much at the start as the one long file. Without `paths` (the list of file patterns in the --- block at the top of a rule), a rule loads at the start like a CLAUDE.md. A field named `globs:` instead is one Claude Code doesn't know, so it ignores it and says nothing. And a rule that CLAUDE.md imports with @ loads with CLAUDE.md, whatever its paths say; no rule needs an import, because Claude Code finds .claude/rules/*.md by itself.
    #
    #   Good practice: scope each rule with a paths: list in its frontmatter and let Claude Code find .claude/rules/ by itself, so the rule loads only for matching files.
    #   Bad practice: leaving paths out, writing globs: instead, or @importing the rule from CLAUDE.md: each way it loads in every session, and nothing warns you.
    #
    #   There is no fix in this step: these are the repairs that change nothing, and Step 3 moves each part with its paths. quick_repairs(now) builds the three, each with one mistake.
    return {
        # split_frontmatter(text)[1] takes the frontmatter off, so the rule has no paths and loads at the start.
        "without paths": now | {name: split_frontmatter(text)[1] for name, text in rules.items()},
        # The same patterns under globs:, a field Claude Code doesn't read, so no rule has paths either.
        "globs: instead of paths:": now | {name: text.replace("\npaths:", "\nglobs:") for name, text in rules.items()},
        # paths are kept, but CLAUDE.md imports every rule with @, and an import loads with CLAUDE.md, at the start.
        "paths, and an @import": now | {"CLAUDE.md": now["CLAUDE.md"] + "".join(f"\n@{name}" for name in rules) + "\n"},
    }


def with_a_copy(moved: dict[str, str], before: dict[str, str]) -> dict[str, str]:
    """The rule is new, and its text also stays in CLAUDE.md, "until we know that the rule works"."""
    # Step 5: Don't keep a copy of the moved part in CLAUDE.md: it hides whether conditional convention loading works.
    #
    #   Somebody wants to keep the text in CLAUDE.md as well, "until we know that the rule works". But then nobody can find out: with the wrong pattern src/api/*.py the rule loads for no file at all, and still no file lacks a standard, because CLAUDE.md has them all. And when the pattern is right, a session carries the text twice.
    #
    #   Good practice: delete the text from CLAUDE.md in the same change that moves it into a rule, so a check can show whether the rule really loads.
    #   Bad practice: keeping a copy in CLAUDE.md "until the rule works": the copy hides a rule that loads for no file, and with a right rule Claude carries the text twice.
    #
    #   There is no fix in this step: it shows why Step 3 takes the part out of CLAUDE.md in the same move. with_a_copy(moved, before) builds the set-up with the copy, and the run checks it with that wrong pattern.
    # The new rule stays, and before[CLAUDE_MD], the long CLAUDE.md with the part still in it, replaces the shortened one.
    return moved | {CLAUDE_MD: before[CLAUDE_MD]}
