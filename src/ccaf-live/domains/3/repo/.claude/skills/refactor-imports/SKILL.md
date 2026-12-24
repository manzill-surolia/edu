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
# Step 5: Use argument-hint frontmatter to prompt developers for required parameters, and name them with `arguments`.
#
#   /refactor-imports needs two module names. While Kofi types, Claude Code shows "[old module] [new module]" after the name, so he knows what comes next. But the hint is only a hint: when Sam invokes the skill without arguments, nothing asks for them or checks them, and $old and $new are simply empty.
#
#   Good practice: show the expected arguments with argument-hint, and have the skill's text say what to do when one is missing, because nothing checks them.
#   Bad practice: trusting argument-hint to require the arguments: it is only shown while you type, so a skill typed without them runs with empty values.
#
#   So this skill uses the frontmatter configuration that SKILL.md files support: the hint, the names in `arguments` so the text can say $old and $new, and a line in the text for when a name is missing: prompt_for(command, typed, shell) fills them in.
# argument-hint shows while somebody types; it asks for nothing and checks nothing.
argument-hint: "[old module] [new module]"
# arguments names the typed words in order, so the text can use $old and $new; a name without a word is empty.
arguments: [old, new]
# Step 7: Restrict tool access during skill execution with `disallowed-tools`: Claude Code denies them until the turn ends.
#
#   /refactor-imports only has to edit import lines; moving or deleting the module is Kofi's job, with git mv. A line in the text that says so is only a request, and disallowed-tools makes it a limit: this time Claude's attempt to rm the old module is denied, though Kofi's mode accepts edits. Once the turn is over and Kofi asks for the move himself, mv runs.
#
#   Good practice: list the tools a skill must never use under disallowed-tools in its frontmatter, so Claude Code enforces the limit instead of trusting a sentence.
#   Bad practice: writing "don't move or delete files" in the skill's text and stopping there: it is a request Claude may not follow, and the command still runs.
#
#   So the skill names the tools it must never use in disallowed-tools, and its text can't talk its way around them: verdict(tool, given, command) checks the command's disallowed-tools first, before anything that allows.
# Bash, PowerShell (a tool of its own on Windows), Write and NotebookEdit are denied, so files change only by Edit.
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
