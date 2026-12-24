---
# The team's rules for test files.
# Loaded by: Claude Code, when Claude opens a file that matches paths,
#   such as src/api/orders.test.ts or src/web/ParcelCard.test.tsx,
#   and not before.
# Claude Code removes the frontmatter, these comments included,
#   before the rule reaches Claude.
# Step 1: Give the rule a paths glob that finds test files in every folder.
#   Why: the tests sit next to the code they test.
#   - `paths` is the only field Claude Code reads from a rule.
paths:
  - "**/*.test.*"
---
# Test files

- One behaviour per test. Name it after the behaviour: "rejects a past delivery date".
- Take parcels, requests and responses from `src/testing/builders.ts`. Don't write them by hand.
- Fake the carrier and the payment provider. Don't mock our own functions.
