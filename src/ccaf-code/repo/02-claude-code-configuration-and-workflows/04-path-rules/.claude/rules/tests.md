---
paths:
  - "**/*.test.ts"
  - "**/*.test.tsx"
---
<!--
  This rule is shaped by FILE TYPE, not by folder: test files live next to the code
  in every package. A subdirectory CLAUDE.md cannot express that; a glob can.
-->

# Test conventions

- One `describe` per exported function; test names read as sentences.
- Use the factories in `test/factories.ts`; never hand-build fixtures inline.
- No real network or clock: use `msw` for HTTP and `vi.useFakeTimers()` for time.
