---
# Alice's own command: show the diff first, then explain it.
#   - Stands for ~/.claude/commands/diff-first.md on her machine.
#   - Call it: /diff-first [path], in all her projects; nobody else has it.
#   - A project command of the same name would lose to hers.
#   - No allowed-tools: git diff is read-only, so it runs without asking.
#   - What she types after the name becomes $ARGUMENTS.
#   - These comment lines don't reach Claude.
description: Show my uncommitted changes as a diff first, then explain them in short lines
argument-hint: "[path]"
---
Show the output of `git diff $ARGUMENTS` first, as it is. Then write one short line per changed file:
what changed and why it matters. Nothing else.
