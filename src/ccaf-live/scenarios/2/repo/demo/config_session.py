"""For the three programs in checks/: who starts Claude Code, which files Claude opens, and what someone types."""

from checks.config_reader import PROJECT

# The home folders. Tom has a new laptop, so his folder doesn't exist.
PRIYA = PROJECT / "home-example" / "priya"
TOM = PROJECT / "home-example" / "tom"

# checks/what_loads.py: the file that brings in legacy/CLAUDE.md
LEGACY_FILE = "legacy/feed.js"

# checks/path_rules.py: what Claude reads in one session, in order, and a rule somebody wants to add
OPENED = ["README.md", "src/web/ParcelCard.tsx", "src/web/ParcelCard.test.tsx",
          "src/api/orders.ts", "src/api/orders.test.ts", "src/shared/log.test.ts"]
DRAFT_RULE = PROJECT / "demo" / "draft-rules" / "jobs.md"

# checks/commands_and_skills.py: what someone types after each command's name, and a sample answer of /map-legacy (written for this page)
TYPED = {"pr-check": "src/api security", "fix-issue": "412 high", "api:endpoint": "GET /orders/{parcelId}"}
MAP_LEGACY_ANSWER = """\
Entry points: `runFeed` in feed.js (cron). `latestEvent` in store.js is exported, but nothing here calls it.
Flow: feed.js splits the work per line, parse.js builds the event, store.js upserts it.
Traps:
- feed.js `runFeed`: if every line is bad, `done` is never called.
- parse.js `eventFromLine`: carrier times have no zone and are read as server time.
- store.js `saveEvent`: two events in the same minute overwrite each other.
"""
