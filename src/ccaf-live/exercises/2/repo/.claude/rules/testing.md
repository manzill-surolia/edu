---
# E2.2 · Rules that load only for matching files
# The team's test conventions. The glob below follows the file name, in any folder: Claude Code loads
# this rule the first time Claude reads or edits src/lib/nights.test.ts, src/api/bookings.test.ts or
# any later *.test.* file. The list says how to name a test, which dates to use and what to leave out.
# Claude Code removes the frontmatter, these comments included, before the rule reaches Claude.
paths: ["**/*.test.*"]
---

# Test conventions

- Name each test after the behaviour: `counts a one-night stay as 1`.
- Use fixed dates, never `new Date()` with no argument.
- One behaviour per test. No network calls.
