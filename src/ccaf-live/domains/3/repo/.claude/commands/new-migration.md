---
# D3.2 · /new-migration: write the next change of the database, with its way back
# A team command, for example /new-migration add the publisher to books.
# $ARGUMENTS in the text is everything you type after the name.
# disable-model-invocation: only a person can start it. Claude never decides alone that the
# database has to change. The command isn't in the list that Claude gets at the start.
# The ! line shows which numbers are taken. The standards for a migration are not repeated here:
# Claude Code loads src/database/CLAUDE.md when Claude opens a file in that folder.
description: Write the next migration of the database, with its way back.
argument-hint: "[what changes]"
disable-model-invocation: true
---

Write the next migration of the shop's database. What changes: $ARGUMENTS

If nothing is named there, ask me what changes and write no file.

These migrations exist:

!`ls src/database/migrations`

1. Read the last one. Take the next number, and a name of one or two words.
2. Write two files in `src/database/migrations/`: `.up.sql` makes the change, `.down.sql` takes it back.
3. Show me both. Don't run them.
