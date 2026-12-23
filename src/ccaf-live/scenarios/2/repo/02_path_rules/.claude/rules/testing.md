---
paths:
  - "**/*.test.*"
---
# Tests

- One behaviour per test. Name it after the behaviour: "rejects a past delivery date".
- Use the builders in `tests/builders.ts`, not hand-written objects.
- Fake the carrier API. Don't mock our own functions.
