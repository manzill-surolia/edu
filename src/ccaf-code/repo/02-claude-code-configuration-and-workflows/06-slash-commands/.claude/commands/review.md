---
description: Review a file or the current diff for bugs, security issues and missing tests
argument-hint: "[path] [focus]"
allowed-tools: Read, Grep, Glob, Bash(git diff:*), Bash(git log:*)
model: claude-opus-5-6
---
<!--
/review: reviews a file or the current diff, and reports without editing.

  - $0 is the target path, $1 the focus; $ARGUMENTS holds both.
  - allowed-tools pre-approves reading, git diff and git log;
    an edit is not listed, so it still needs approval.

Run:
  Copy .claude/commands/review.md into a repository, start claude, type:
    /review src/payments/refunds.py security
  ($0 = src/payments/refunds.py, $1 = security, $ARGUMENTS = both)
-->

Review the code below. Report problems only; do not edit any file.

## What to review

- Target: `$0` (if empty, review the uncommitted diff shown below)
- Focus: $1 (if empty, cover everything in the checklist)

## Current diff

!`git diff --stat`

!`git diff`

## Checklist, in this order

1. **Correctness**: logic errors, off-by-one, unhandled `None`, wrong error handling.
2. **Security**: injection, secrets in code or logs, missing auth checks, unsafe deserialisation.
3. **Tests**: is every behaviour change covered? Name the missing test cases.
4. **Readability**: only if it hides a bug or will cause one.

## Report format

For each finding, one line:

`[severity: high|medium|low] path:line — problem — suggested fix`

End with `Verdict: approve | request changes`. If there are no findings, say so in one line.
