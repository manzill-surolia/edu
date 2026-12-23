# legacy · The old carrier feed, still live

| File | What it does |
| --- | --- |
| `CLAUDE.md` | S2.1 Rules for this folder only. Claude gets them when it works in here |
| `feed.js` | Entry point: a cron job calls `runFeed()` with the carrier's lines |
| `parse.js` | One line of the feed becomes an event |
| `store.js`, `db.js` | Saves and reads events in the old MySQL database |

`/map-legacy legacy/` explains this code before you change it (S2.3). It has three traps; see if you can find them first.

**Remember:** rules for one folder fit in that folder's `CLAUDE.md`. Rules for a file type spread over many folders need a glob in `.claude/rules/`.
