<!--
How the database changes from one version to the next.
  - Loaded by: only src/database/CLAUDE.md imports it, so it loads
    when Claude works in src/database/.
  - Nobody who writes a web page carries it.
  - Parts: the way back, the names of the files, what never changes.
Not a CLAUDE.md: the docs don't promise to strip this comment,
so count it as context.
-->
# Migrations

- Every migration has a way back. Try it before you commit.
- One number, two files in `src/database/migrations/`: `001_orders.up.sql` and `001_orders.down.sql`.
- Never edit a migration that is on the main branch. Write the next one.
