<!--
D3.1 · The folder level: what holds in src/database/ and nowhere else
Claude Code loads this file when Claude reads or edits a file in this folder, not at launch. It is in git like every
file here. Parts: one standard of the folder, then the import that only this folder needs.
Claude Code takes comments like this one out of a CLAUDE.md, so they cost no context.
-->
# src/database

<!-- Step 7: What belongs to one folder goes into its CLAUDE.md, and the page it imports comes along only with this file. -->
- Changes that belong together run in one transaction.
- How the database changes: @../../docs/migrations.md
