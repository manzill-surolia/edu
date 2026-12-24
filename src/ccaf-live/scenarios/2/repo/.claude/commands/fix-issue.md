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
# Step 6: Configure allowed-tools in skill frontmatter, which today pre-approves calls: here only git switch -c.
#
#   Item 2 of /fix-issue makes a branch with git switch -c, and that command would stop the run to ask for permission. Older docs said allowed-tools limits which tools may run; today it only skips that question for the calls it lists, until your next message, and every other call, such as gh issue view, follows your permission rules.
#
#   Good practice: list in allowed-tools only the exact commands a command needs, because it pre-approves them without asking and does not restrict any other tool.
#   Bad practice: believing allowed-tools limits a command to the tools it lists, as older docs said: every other tool is still available, under your usual permission rules.
#
#   So allowed-tools names one pattern, the branch command, and nothing else; checks/commands_and_skills.py says what each call does while the command runs, with may_use(skill, call).
# Only the branch command is pre-approved: covers(rule, call) shows that Bash(git switch -c fix-412) fits this pattern.
allowed-tools: Bash(git switch -c fix-*)
# Step 4: Use $0 and $1 for each word typed, and argument-hint to prompt developers for required parameters.
#
#   /fix-issue 412 high brings two words with two jobs: the issue number goes into gh issue view and the branch name, the priority into a sentence. Words are numbered from 0, so $0 is 412 and $1 is high; type only /fix-issue 412 and "$1" stays in the text as it is.
#
#   Good practice: when a command takes several words, give each its own place ($0, $1) and add an argument-hint, so the menu shows what to type and in which order.
#   Bad practice: leaving the order of the words to memory: someone types the priority first, and Claude uses "high" as the issue number.
#
#   So the text says $0 and $1, and the hint "[issue] [priority]" asks for both; words_of(typed) splits the words as a shell does, and prompt_for(command, typed) puts each in its place.
# The hint shows [issue] [priority] after /fix-issue while you type, so you know both words are wanted, in that order.
argument-hint: "[issue] [priority]"
---
Fix GitHub issue #$0. Its priority is $1.

1. Read the issue with gh issue view $0. Ask me if it is unclear.
2. Make a branch: git switch -c fix-$0
3. Write a test that fails because of the bug, then fix the code until it passes.
4. If the priority is high, change as little as you can and list what can wait.

Don't commit. Tell me what you changed in two sentences or fewer.
