<!--
The folder level: what holds in src/database/ and nowhere else.
  - Loaded by: Claude Code, when Claude reads or edits a file here,
    not at launch. It is in git like every file here.
  - Parts: one standard of the folder, then the import
    that only this folder needs.
Claude Code takes comments like this one out, so they cost no context.
-->
# src/database

<!-- Good practice: import a long page from the CLAUDE.md of the one folder that needs it, so it loads only when Claude Code works there and other sessions never carry it. -->
<!-- Bad practice: importing every specialist page from the root CLAUDE.md: each one then loads at the start of every session, even for work far from that folder. -->
<!-- Step 7: -->
<!-- The folder's own standard: it holds here and nowhere else. -->
- Changes that belong together run in one transaction.
<!-- The import: docs/migrations.md comes along only with this file. -->
- How the database changes: @../../docs/migrations.md
