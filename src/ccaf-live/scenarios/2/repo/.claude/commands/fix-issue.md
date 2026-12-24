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

#   Good practice: list in allowed-tools only the exact commands a command needs, because it pre-approves them without asking and does not restrict any other tool.

#   Bad practice: believing allowed-tools limits a command to the tools it lists, as older docs said: every other tool is still available, under your usual permission rules.

# Step 6:

allowed-tools: Bash(git switch -c fix-*)

#   Good practice: when a command takes several words, give each its own place ($0, $1) and add an argument-hint, so the menu shows what to type and in which order.

#   Bad practice: leaving the order of the words to memory: someone types the priority first, and the model uses "high" as the issue number.

# Step 4:

argument-hint: "[issue] [priority]"
---
Fix GitHub issue #$0. Its priority is $1.

1. Read the issue with gh issue view $0. Ask me if it is unclear.
2. Make a branch: git switch -c fix-$0
3. Write a test that fails because of the bug, then fix the code until it passes.
4. If the priority is high, change as little as you can and list what can wait.

Don't commit. Tell me what you changed in two sentences or fewer.
