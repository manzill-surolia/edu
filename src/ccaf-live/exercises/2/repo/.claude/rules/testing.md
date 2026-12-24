---
# The team's test conventions, for every *.test.* file in any folder.
#   - Loaded by: Claude Code, the first time Claude reads or edits one,
#     such as src/lib/nights.test.ts or a later test file.
#   - Parts: how to name a test, which dates to use, what to leave out.
#   - Claude Code removes the frontmatter, these comments included.
paths: ["**/*.test.*"]
---

# Test conventions

- Name each test after the behaviour: `counts a one-night stay as 1`.
- Use fixed dates, never `new Date()` with no argument.
- One behaviour per test. No network calls.
