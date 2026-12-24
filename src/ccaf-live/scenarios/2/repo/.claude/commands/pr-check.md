---
# /pr-check: the team's check before a pull request.
# Git shares .claude/commands/, so everyone who clones has it.
# Call: /pr-check [path] [focus], e.g. /pr-check src/api security,
#   before you open the pull request.
# The ! line runs git diff before Claude sees the text, and its output
#   takes the line's place. It must pass your permission rules, or
#   (outside auto mode) the whole command stops: allowed-tools
#   pre-approves that git diff.
# The 3 questions repeat team standards: docs/pull-requests.md,
#   .claude/rules/api.md and .claude/rules/security.md.
# The last line keeps the check read-only.
description: Check the current change against our pull request checklist
allowed-tools: Bash(git diff *)
# Step 3: Write project-scoped slash commands in .claude/commands/, with $ARGUMENTS where your words should go.
#
#   /pr-check is in git, so the whole team has it, and it must work for any change: Priya types /pr-check src/api security, and Claude Code puts "src/api security" where the text says $ARGUMENTS. The hint "[path] [focus]" shows while she types, so nobody has to remember what goes there.
#
#   Good practice: turn a check you repeat into a project slash command in git, with $ARGUMENTS for what changes each time, so every teammate's Claude runs the same check.
#   Bad practice: typing the pull request checklist by hand each time: the wording drifts, steps get skipped, and each teammate's Claude checks something different.
#
#   So the text has one $ARGUMENTS and the frontmatter an argument-hint; checks/commands_and_skills.py fills the words in as Claude Code does, with prompt_for(command, typed).
# The hint shows after /pr-check while you type; the words you type then take the place of $ARGUMENTS in the text below.
argument-hint: "[path] [focus]"
---
Check this change before it becomes a pull request. Path and focus: $ARGUMENTS

Changed files since this branch left main:
!`git diff --stat --merge-base main`

1. Is there a test that fails without the change?
2. Does an API change have an entry in `src/api/openapi.yaml`?
3. Does any log line contain a customer's address or phone number?

One line per problem, with file and line number. Don't edit anything.
