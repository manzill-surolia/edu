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


# one_long_file(): the set-up before, with every rule's text in CLAUDE.md.
#   def one_long_file(...)  makes a function with this name
#   now: dict[str, str]     input: today's set-up: file name -> its text
#   -> dict[str, str]       returns the old set-up, in the same form
def one_long_file(now: dict[str, str]) -> dict[str, str]:
    # We start an empty list, rules, for the names of today's rule files.
    rules = []

    # We go through the names of all files: a for loop over a dict gives its keys.
    for name in now:
        # If is_rule(name) finds ".claude/rules/" in the name, we add the name to rules with append().
        if is_rule(name):
            rules.append(name)

    #   Good practice: keep CLAUDE.md to what holds for every file, and move file-specific standards into path-scoped rules, so the model carries only what applies.

    #   Bad practice: one long CLAUDE.md with every area's standards: a Terraform edit still carries the React test rules, using context on text that doesn't apply.

    # Step 1:

    # The text of every rule, without its frontmatter, in a list.
    #   for name in rules       goes through the rule files' names
    #   now[name]               finds a rule file's whole text by its name
    #   split_frontmatter(...)  gives two things: the fields, and the text
    #   [1]                     the second one: the text under the --- lines
    parts = [split_frontmatter(now[name])[1] for name in rules]

    # The rules leave .claude/rules/: we start an empty dict, kept, for the files that stay.
    kept = {}

    # We go through now.items(): each file's name and its text, as a pair.
    for name, text in now.items():
        # If the file is not one of the rules, we keep its text in kept, under its name.
        if name not in rules:
            kept[name] = text

    # We join CLAUDE.md's text and every part into one long text with "\n".join(): the rules' texts go at its end, and CLAUDE.md loads at the start of every session.
    #   [now[CLAUDE_MD], *parts]  one list: CLAUDE.md's text, then each part
    #   "\n".join(...)            one text, with a line break between them
    long_claude_md = "\n".join([now[CLAUDE_MD], *parts])

    # We return the kept files with the long CLAUDE.md in place of the short one (the | sign merges two dicts).
    #   {CLAUDE_MD: ...}  a dict with one key: the long CLAUDE.md
    #   kept | {...}      both dicts in one; the right one's CLAUDE.md wins
    return kept | {CLAUDE_MD: long_claude_md}


# quick_repairs(): three set-ups; each has a file per area in .claude/rules/, and one mistake.
#   def quick_repairs(...)  makes a function with this name
#   now: dict[str, str]     input: today's set-up: file name -> its text
#   -> dict[str, dict]      returns each repair's name -> its set-up
def quick_repairs(now: dict[str, str]) -> dict[str, dict]:
    # We start an empty dict, rules, for today's rule files: name -> text.
    rules = {}

    # We go through now.items(): each file's name and its text, as a pair.
    for name, text in now.items():
        # If is_rule(name) says the file is in .claude/rules/, we keep its text in rules, under its name.
        if is_rule(name):
            rules[name] = text

    #   Good practice: scope each rule with a paths: list in its frontmatter and let Claude Code find .claude/rules/ by itself, so the rule loads only for matching files.

    #   Bad practice: leaving paths out, writing globs: instead, or @importing the rule from CLAUDE.md: each way it loads in every session, and nothing warns you.

    # Step 2:

    # We return three set-ups in a dict, each under the name of its mistake.
    return {
        # split_frontmatter(text)[1] takes the frontmatter off, so the rule has no paths and loads at the start.
        #   {name: ... for ...}         a short for loop that makes a dict
        #   rules.items()               pairs: a rule's name and its text
        #   split_frontmatter(text)[1]  the text under the --- lines
        #   now | {...}                 today's files, but with these rules
        "without paths": now | {name: split_frontmatter(text)[1] for name, text in rules.items()},

        # The same patterns under globs:, a field Claude Code doesn't read, so no rule has paths either.
        #   text.replace(a, b)      the rule's text, with b where a was
        #   "\npaths:", "\nglobs:"  the line "paths:" becomes "globs:"
        #   now | {...}             today's files, but with these rules
        "globs: instead of paths:": now | {name: text.replace("\npaths:", "\nglobs:") for name, text in rules.items()},

        # paths are kept, but CLAUDE.md imports every rule with @, and an import loads with CLAUDE.md, at the start.
        #   f"\n@{name}"              one line: @.claude/rules/terraform.md
        #   for name in rules         goes through the rule files' names
        #   "".join(...)              joins the lines, with nothing between
        #   now["CLAUDE.md"] + ...    CLAUDE.md's text, then these lines
        #   now | {"CLAUDE.md": ...}  today's files, with this CLAUDE.md
        "paths, and an @import": now | {"CLAUDE.md": now["CLAUDE.md"] + "".join(f"\n@{name}" for name in rules) + "\n"},
    }


#   Good practice: delete the text from CLAUDE.md in the same change that moves it into a rule, so a check can show whether the rule really loads.

#   Bad practice: keeping a copy in CLAUDE.md "until the rule works": the copy hides a rule that loads for no file, and with a right rule the model carries the text twice.

# with_a_copy(): the rule is new, and its text also stays in CLAUDE.md, "until we know that the rule works".
#   def with_a_copy(...)    makes a function with this name
#   moved: dict[str, str]   input: the set-up after a part became a rule
#   before: dict[str, str]  input: the set-up before, one long CLAUDE.md
#   -> dict[str, str]       returns the set-up with the rule and the copy
def with_a_copy(moved: dict[str, str], before: dict[str, str]) -> dict[str, str]:
    # Step 5:

    # We return the moved set-up, but with the CLAUDE.md from before the move.
    #   before[CLAUDE_MD]  the old text, which still holds the part
    #   {CLAUDE_MD: ...}   a dict with one key, ".claude/CLAUDE.md"
    #   moved | {...}      a new dict: moved's files, with that CLAUDE.md
    return moved | {CLAUDE_MD: before[CLAUDE_MD]}
