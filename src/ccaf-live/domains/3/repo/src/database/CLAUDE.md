<!--
The folder level: what holds in src/database/ and nowhere else.
  - Loaded by: Claude Code, when Claude reads or edits a file here,
    not at launch. It is in git like every file here.
  - Parts: one standard of the folder, then the import
    that only this folder needs.
Claude Code takes comments like this one out, so they cost no context.
-->
# src/database

<!-- Step 7: -->
<!-- The folder's own standard: it holds here and nowhere else. -->
- Changes that belong together run in one transaction.
<!-- The import: docs/migrations.md comes along only with this file. -->
- How the database changes: @../../docs/migrations.md
