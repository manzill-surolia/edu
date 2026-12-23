---
name: release
description: Tag a new version and push the tag so that CI publishes it.
argument-hint: "[version]"
disable-model-invocation: true
---
1. Stop if the working tree has changes or the branch isn't main.
2. Write the changelog entry for $ARGUMENTS and commit it.
3. Create the tag `v$ARGUMENTS` and push it.
