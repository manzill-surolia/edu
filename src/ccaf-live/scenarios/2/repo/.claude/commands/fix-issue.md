---
# S2.3 · Slash commands and forked skills
# /fix-issue: fix one GitHub issue, test first, on its own branch. A team command: git shares it.
# Type the issue number, then its priority: /fix-issue 412 high. Words are split like a shell splits them,
# so "very high" in quotes is one word. Positions count from 0: $0 is the first word (412), $1 the second
# (high). $ARGUMENTS[0] is the long form of $0, and $ARGUMENTS is everything you typed.
# description is what Claude matches to start it by itself; argument-hint shows while you type.
# allowed-tools pre-approves one command for this turn: the branch that item 2 makes.
description: Fix a GitHub issue, test first, on its own branch
# Step 6: allowed-tools only skips the permission question, and only until your next message. git switch -c would
# ask, so it is listed. Every other call, such as gh issue view, still goes through your permission rules.
allowed-tools: Bash(git switch -c fix-*)
# Step 4: Each word has a number, counted from 0. A number with no word stays as it is: /fix-issue 412 leaves
# "$1" in the text, so give both words.
argument-hint: "[issue] [priority]"
---
Fix GitHub issue #$0. Its priority is $1.

1. Read the issue with gh issue view $0. Ask me if it is unclear.
2. Make a branch: git switch -c fix-$0
3. Write a test that fails because of the bug, then fix the code until it passes.
4. If the priority is high, change as little as you can and list what can wait.

Don't commit. Tell me what you changed in two sentences or fewer.
