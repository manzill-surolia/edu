---
# S2.3 · Slash commands and forked skills
# /pr-check: the team's check before a pull request. Git shares .claude/commands/, so everyone who clones has it.
# Type it before you open the pull request: /pr-check [path] [focus], for example /pr-check src/api security.
# The ! line runs git diff before Claude sees the text, and its output takes the line's place. It must pass your
# permission rules, or (outside auto mode) the whole command stops; allowed-tools pre-approves that git diff.
# The 3 questions repeat team standards: docs/pull-requests.md, .claude/rules/api.md, .claude/rules/security.md.
# The last line keeps the check read-only.
description: Check the current change against our pull request checklist
allowed-tools: Bash(git diff *)
# Step 3: What you type after the name replaces $ARGUMENTS below. The hint shows while you type.
argument-hint: "[path] [focus]"
---
Check this change before it becomes a pull request. Path and focus: $ARGUMENTS

Changed files since this branch left main:
!`git diff --stat --merge-base main`

1. Is there a test that fails without the change?
2. Does an API change have an entry in `src/api/openapi.yaml`?
3. Does any log line contain a customer's address or phone number?

One line per problem, with file and line number. Don't edit anything.
