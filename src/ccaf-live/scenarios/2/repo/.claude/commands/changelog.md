---
# S2.3 · Slash commands and forked skills
# /changelog: draft the changelog entry for the next release from the recent commits, for you to read.
# Type /changelog, or /changelog 1.4.0 for a version in the heading. The text has no placeholder, so Claude
# Code adds what you type at the end, as ARGUMENTS: 1.4.0.
# disable-model-invocation: only you can start it, Claude never does. model: haiku runs it on Haiku, a cheaper
# model. That field is for a run you start with /changelog (plan mode, auto mode or a model limit can keep the
# session's model), so the two fit together.
# The ! line runs git log before Claude sees the text, and its output takes the line's place. It never asks you:
# outside auto mode, a check that doesn't allow it stops the whole command. So allowed-tools pre-approves it, as the
# skills docs advise for a ! line, though git log is read-only (Claude's own git log in /map-legacy needs no entry).
description: Draft the changelog entry for the next release from recent commits
argument-hint: "[version]"
disable-model-invocation: true
model: haiku
allowed-tools: Bash(git log *)
---
Recent commits, newest first, with their tags:
!`git log --oneline --decorate -30`

Draft the changelog entry for the commits after the newest tag, or all of them if there is no tag. If a version
follows as ARGUMENTS, put it in the heading. Group the lines under Added, Changed and Fixed, one short line each,
in words a customer understands. Leave out commits that only touch tests or tooling. Print the entry; don't write
any file.
