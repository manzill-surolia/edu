<!--
The folder level: rules for legacy/ only.
  - Loaded by: Claude Code once Claude reads or edits a file in legacy/,
    not at launch.
  - Parts: the old style, the old database, the skill to run first.
  - Claude Code strips block comments like this one from CLAUDE.md
    files, so they cost no context.
-->
# legacy: the old carrier feed

<!-- Good practice: put rules for one folder in a CLAUDE.md inside that folder, so the model gets them only when it works there and other sessions stay uncluttered. -->
<!-- Bad practice: putting an old folder's ES5 and MySQL rules in the root CLAUDE.md: every session pays for them, and the model may apply them to new TypeScript code. -->
<!-- Step 5: -->
<!-- The old style: fix a bug the way the file is written, so the change stays small. -->
- ES5 with callbacks, and no build step. Fix a bug in that style; don't modernise the file on the way.
<!-- The old database, which nothing in src/ uses. -->
- This folder still uses the old MySQL database. `src/` uses Postgres.
<!-- The skill to run first: the team's /map-legacy skill in .claude/skills/ maps a module before anyone changes it. -->
- Run `/map-legacy legacy/` before you change anything here.
