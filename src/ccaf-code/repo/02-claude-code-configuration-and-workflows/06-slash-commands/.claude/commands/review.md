---
description: Review a file or the current diff for bugs, security issues and missing tests
argument-hint: "[path] [focus]"
allowed-tools: Read, Grep, Glob, Bash(git diff:*), Bash(git log:*)
model: claude-opus-5-6
---
<!--
Topic 2.6 · Custom slash commands — creation, structure, and distribution
Domain 2 · Claude Code Configuration & Workflows (20%)

WHAT THE EXAM TESTS
  - A command is a Markdown file; its name is the command (/review). Project commands live
    in .claude/commands/, personal ones in ~/.claude/commands/, subfolders namespace them.
  - Frontmatter: description (shown in the / menu), argument-hint, allowed-tools (run
    without asking while the command runs), model.
  - Placeholders: $ARGUMENTS (everything typed after the name), $0 $1 ... (positional, from 0).
  - !`command` runs a shell command BEFORE the prompt is sent and inlines its output;
    @path attaches a file's contents.
  - Distribution: commit to the repo for a team, plugins + marketplaces for an organisation.

KEY IDEAS
  - A command is a saved prompt that runs when the USER types it. A skill can be chosen by
    the MODEL when a request matches its description. That is the main difference.
  - allowed-tools narrows and pre-approves: here the reviewer can read and run git diff,
    but Edit and Write are not listed, so any edit still needs approval.
  - !`...` lines need a matching Bash(...) entry in allowed-tools, or they cannot run.
  - Distractor: "Put the review checklist in CLAUDE.md so /review can use it." It would
    load in every session; the command body loads only when /review runs.

RUN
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
