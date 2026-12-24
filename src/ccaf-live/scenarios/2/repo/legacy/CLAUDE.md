<!--
The folder level: rules for legacy/ only.
  - Loaded by: Claude Code once Claude reads or edits a file in legacy/,
    not at launch.
  - Parts: the old style, the old database, the skill to run first.
  - Claude Code strips block comments like this one from CLAUDE.md
    files, so they cost no context.
-->
# legacy: the old carrier feed

<!-- Step 5: Put the rules for legacy/ in a CLAUDE.md in that folder.
     Why: it costs no context until Claude reads or edits a file in legacy/.
-->
- ES5 with callbacks, and no build step. Fix a bug in that style; don't modernise the file on the way.
- This folder still uses the old MySQL database. `src/` uses Postgres.
- Run `/map-legacy legacy/` before you change anything here.
