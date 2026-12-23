---
paths: ["**/*.test.*"]
---

# Test conventions

- Name each test after the behaviour: `counts a one-night stay as 1`.
- Use fixed dates, never `new Date()` with no argument.
- One behaviour per test. No network calls.
