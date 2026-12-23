---
description: Check the current change against our pull request checklist
allowed-tools: Bash(git diff *)
# Step 3: What you type after the name replaces $ARGUMENTS below. The hint shows while you type.
argument-hint: "[path] [focus]"
---
Check this change before it becomes a pull request. Path and focus: $ARGUMENTS

Changed files since this branch left main:
!`git diff --stat --merge-base main`

1. Is there a test that fails without the change?
2. Does an API change have an entry in `src/api/openapi.yaml`?
3. Does any log line contain a customer's address or phone number?

One line per problem, with file and line number. Don't edit anything.
