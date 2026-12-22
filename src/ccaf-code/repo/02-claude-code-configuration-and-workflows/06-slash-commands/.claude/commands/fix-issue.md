---
description: Fix a GitHub issue by number, starting with a failing test
argument-hint: "<issue-number>"
allowed-tools: Bash(gh issue view:*), Bash(npm test:*), Read, Grep, Glob, Edit
---
<!--
  Second command in this folder. Shows the most common pattern: $ARGUMENTS feeds a
  !`gh ...` line, so the issue text is already in the prompt when Claude starts.
  The order of steps is part of the prompt: test first, then the fix, then the full run.
  Usage: /fix-issue 1234
-->

Fix GitHub issue #$ARGUMENTS.

## The issue

!`gh issue view $ARGUMENTS --json title,body,labels`

## Steps

1. Restate the bug in one sentence and find the code involved.
2. Write a test that fails because of the bug. Run it and show it failing.
3. Make the smallest change that fixes it. Run the test again and show it passing.
4. Run the whole suite with `npm test`.
5. Summarise: cause, fix, files changed, and the test that now guards it.
