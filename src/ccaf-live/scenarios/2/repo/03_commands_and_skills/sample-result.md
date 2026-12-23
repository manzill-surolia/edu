Entry points: `runFeed` in feed.js (cron), `latestEvent` in store.js (parcel page).
Flow: feed.js splits the work per line, parse.js builds the event, store.js upserts it.
Traps:
- feed.js `runFeed`: if the last line is bad, `done` is never called.
- parse.js `eventFromLine`: carrier times have no zone and are read as server time.
- store.js `saveEvent`: two events in the same minute overwrite each other.
