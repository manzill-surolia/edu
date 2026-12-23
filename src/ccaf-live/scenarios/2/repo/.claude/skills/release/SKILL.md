---
# S2.3 · Slash commands and forked skills
# /release: write the changelog entry, then tag the version and push the tag, so that CI publishes it.
# Type /release 1.4.0 when main is ready; $ARGUMENTS is the version, in the entry and in the tag v1.4.0.
# disable-model-invocation: only you can start it. A push can't be taken back, so Claude never starts a release
# on its own because a request sounded like one. Item 1 stops it when there are changes or the branch isn't main.
name: release
description: Tag a new version and push the tag so that CI publishes it.
argument-hint: "[version]"
disable-model-invocation: true
---
1. Stop if the working tree has changes or the branch isn't main.
2. Write the changelog entry for $ARGUMENTS and commit it.
3. Create the tag `v$ARGUMENTS` and push it.
