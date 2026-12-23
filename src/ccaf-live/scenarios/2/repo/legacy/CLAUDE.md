# legacy: the old carrier feed

<!-- Step 5: This file waits until Claude reads or edits a file in legacy/. Until then it costs no context. -->
- ES5 with callbacks, and no build step. Fix a bug in that style; don't modernise the file on the way.
- This folder still uses the old MySQL database. `src/` uses Postgres.
- Run `/map-legacy legacy/` before you change anything here.
