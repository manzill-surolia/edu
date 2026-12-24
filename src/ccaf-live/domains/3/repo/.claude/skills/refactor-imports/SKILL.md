---
# /refactor-imports: change one import path everywhere, nothing else.
#   - A team skill, for when a Python module gets a new place:
#     /refactor-imports src.api.middleware.error_reply src.api.errors
#   - The ! line searches before Claude starts. On Mac and Linux Claude
#     greps in Bash, and this skill takes Bash away: the result is here.
#   - allowed-tools: Edit only saves the question for each file.
#     It is no list of what the skill may use.
name: refactor-imports
description: Change an import path in every Python file that uses it, and nothing else. Use when a module gets a new place.
allowed-tools: Edit

#   Good practice: show the expected arguments with argument-hint, and have the skill's text say what to do when one is missing, because nothing checks them.

#   Bad practice: trusting argument-hint to require the arguments: it is only shown while you type, so a skill typed without them runs with empty values.

# Step 5:

argument-hint: "[old module] [new module]"
# arguments names the typed words in order, so the text can use $old and $new; a name without a word is empty.
arguments: [old, new]

#   Good practice: list the tools a skill must never use under disallowed-tools in its frontmatter, so Claude Code enforces the limit instead of trusting a sentence.

#   Bad practice: writing "don't move or delete files" in the skill's text and stopping there: it is a request the model may not follow, and the command still runs.

# Step 7:

disallowed-tools: Bash PowerShell Write NotebookEdit
---

Change every import of `$old` to `$new`.

If one of the two names is missing, change nothing. Answer: "Type it again with both names, for example /refactor-imports
src.api.middleware.error_reply src.api.errors".

The import lines of the shop's Python code:

!`git grep --no-index -nE "^ *(from|import) " -- "src/*.py"`

1. Take the files with a line that imports `$old`. Read each one.
2. Edit that line. Change nothing else in the file.
3. Don't move or delete a file. Whoever typed the command does that, with `git mv`.

Name the files you changed, and say whether the module itself still has to move.
