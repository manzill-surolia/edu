<!--
S2.1 · CLAUDE.md levels and imports: what loads, in which order
The folder level: Claude Code loads it once Claude reads or edits a file in legacy/, not at launch.
Rules for this folder only: the old style, the old database, and the skill to run before a change.
Claude Code strips block comments like this one from CLAUDE.md files, so they cost no context.
-->
# legacy: the old carrier feed

<!-- Step 5: This file waits until Claude reads or edits a file in legacy/. Until then it costs no context. -->
- ES5 with callbacks, and no build step. Fix a bug in that style; don't modernise the file on the way.
- This folder still uses the old MySQL database. `src/` uses Postgres.
- Run `/map-legacy legacy/` before you change anything here.
