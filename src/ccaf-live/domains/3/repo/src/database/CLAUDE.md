<!--
The folder level: what holds in src/database/ and nowhere else.
  - Loaded by: Claude Code, when Claude reads or edits a file here,
    not at launch. It is in git like every file here.
  - Parts: one standard of the folder, then the import
    that only this folder needs.
Claude Code takes comments like this one out, so they cost no context.
-->
# src/database

<!-- Step 7: Use @import to selectively include relevant standards files in this folder's CLAUDE.md.

     Only work in src/database/ changes the database, so the page on migrations, docs/migrations.md, is needed here and nowhere else. The people who look after this folder know that, and that maintainer domain knowledge decides what this file imports: a session that only works in src/api/ never loads the page.

     Good practice: import a long page from the CLAUDE.md of the one folder that needs it, so it loads only when Claude works there and other sessions never carry it.
     Bad practice: importing every specialist page from the root CLAUDE.md: each one then loads at the start of every session, even for work far from that folder.

     So the folder's own standard and its one import live in src/database/CLAUDE.md, which loads only when Claude works with a file of this folder: Session.open_file(path) loads it, and the page it imports with it.
-->
<!-- The folder's own standard: it holds here and nowhere else. -->
- Changes that belong together run in one transaction.
<!-- The import: docs/migrations.md comes along only with this file. -->
- How the database changes: @../../docs/migrations.md
