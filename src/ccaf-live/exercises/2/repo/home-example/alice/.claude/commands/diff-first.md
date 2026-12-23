---
# E2.1 · A project CLAUDE.md that reaches the whole team
# Alice's own command. It stands for ~/.claude/commands/diff-first.md on her machine: she can type
# /diff-first in all her projects, and nobody else has it. If a project had a diff-first command too,
# hers would run for her, because a personal command beats a project one of the same name.
# No allowed-tools: git diff is read-only, so it runs without asking anyway. Whatever she types after
# the name, a path or nothing, becomes $ARGUMENTS. These comment lines don't reach Claude.
description: Show my uncommitted changes as a diff first, then explain them in short lines
argument-hint: "[path]"
---
Show the output of `git diff $ARGUMENTS` first, as it is. Then write one short line per changed file:
what changed and why it matters. Nothing else.
