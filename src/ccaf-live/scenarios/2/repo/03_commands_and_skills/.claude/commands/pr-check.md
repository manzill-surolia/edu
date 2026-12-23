---
description: Check the current change against our pull request checklist
argument-hint: "[path] [focus]"
allowed-tools: Bash(git diff *)
---
Check this change before it becomes a pull request. Path and focus: $ARGUMENTS

Changed files since this branch left main:
!`git diff --stat --merge-base main`

1. Is there a test that fails without the change?
2. Does an API change have an entry in `openapi.yaml`?
3. Does any log line contain a customer's address or phone number?

One line per problem, with file and line number. Don't edit anything.
