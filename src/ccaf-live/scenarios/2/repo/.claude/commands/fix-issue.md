---
# /fix-issue: fix one GitHub issue, test first, on its own branch.
# A team command: git shares it.
# Call: /fix-issue 412 high (the issue number, then its priority).
#   Words are split like a shell splits them: "very high" is one word.
#   $0 is the first word (412), $1 the second (high).
#   $ARGUMENTS[0] is the long form of $0; $ARGUMENTS is all you typed.
# description is what Claude matches to start it by itself;
#   argument-hint shows while you type.
# allowed-tools pre-approves one command for this turn: the branch
#   that item 2 makes.
description: Fix a GitHub issue, test first, on its own branch
# Step 6: Pre-approve only the command that would ask: git switch -c.
#   Why: git switch -c would stop the command to ask for permission.
#   - allowed-tools only skips that question, until your next message.
#   - Other calls, such as gh issue view, follow your permission rules.
allowed-tools: Bash(git switch -c fix-*)
# Step 4: Use $0 and $1 for the first and the second word typed.
#   Why: each typed word can then go to its own place in the text.
#   - Words are numbered from 0: $0 is the issue, $1 its priority.
#   - A number with no word stays: /fix-issue 412 leaves "$1", so give both.
argument-hint: "[issue] [priority]"
---
Fix GitHub issue #$0. Its priority is $1.

1. Read the issue with gh issue view $0. Ask me if it is unclear.
2. Make a branch: git switch -c fix-$0
3. Write a test that fails because of the bug, then fix the code until it passes.
4. If the priority is high, change as little as you can and list what can wait.

Don't commit. Tell me what you changed in two sentences or fewer.
