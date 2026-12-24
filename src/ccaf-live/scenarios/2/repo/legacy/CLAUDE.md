<!--
The folder level: rules for legacy/ only.
  - Loaded by: Claude Code once Claude reads or edits a file in legacy/,
    not at launch.
  - Parts: the old style, the old database, the skill to run first.
  - Claude Code strips block comments like this one from CLAUDE.md
    files, so they cost no context.
-->
# legacy: the old carrier feed

<!-- Step 5: Keep the rules for legacy/ in that folder: subdirectory CLAUDE.md files load only when Claude works there.

The old carrier feed is ES5 with callbacks on MySQL, while src/ is TypeScript on Postgres. Those rules would only confuse a session spent on src/, so they wait in this file, and Claude Code adds them once Claude reads or edits a file in legacy/, such as legacy/feed.js; until then they cost no context.

Good practice: put rules for one folder in a CLAUDE.md inside that folder, so Claude gets them only when it works there and other sessions stay uncluttered.
Bad practice: putting an old folder's ES5 and MySQL rules in the root CLAUDE.md: every session pays for them, and Claude may apply them to new TypeScript code.

So the folder's rules live in a CLAUDE.md inside it; load_for_file(opened, say) in checks/what_loads.py finds the CLAUDE.md of each folder above the opened file, top folder first.
-->
<!-- The old style: fix a bug the way the file is written, so the change stays small. -->
- ES5 with callbacks, and no build step. Fix a bug in that style; don't modernise the file on the way.
<!-- The old database, which nothing in src/ uses. -->
- This folder still uses the old MySQL database. `src/` uses Postgres.
<!-- The skill to run first: the team's /map-legacy skill in .claude/skills/ maps a module before anyone changes it. -->
- Run `/map-legacy legacy/` before you change anything here.
