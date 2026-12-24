<!--
The folder level: what holds in src/database/ and nowhere else.
  - Loaded by: Claude Code, when Claude reads or edits a file here,
    not at launch. It is in git like every file here.
  - Parts: one standard of the folder, then the import
    that only this folder needs.
Claude Code takes comments like this one out, so they cost no context.
-->
# src/database

<!-- Step 7: Put what belongs to one folder into that folder's CLAUDE.md.
     Why: only work in this folder needs it.
     - The page it imports comes along only with this file.
-->
- Changes that belong together run in one transaction.
- How the database changes: @../../docs/migrations.md
