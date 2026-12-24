---
# The team's rules for test files.
# Loaded by: Claude Code, when Claude opens a file that matches paths,
#   such as src/api/orders.test.ts or src/web/ParcelCard.test.tsx,
#   and not before.
# Claude Code removes the frontmatter, these comments included,
#   before the rule reaches Claude.

#   Good practice: scope a rule with a paths glob such as **/*.test.*, so it reaches the model for every matching file wherever it sits, including in folders added later.

#   Bad practice: scoping a test rule to one folder, such as src/api/**: test files elsewhere never bring it, and the model writes those tests without the team's rules.

# Step 1:

paths:
  - "**/*.test.*"
---

# Test files

- One behaviour per test. Name it after the behaviour: "rejects a past delivery date".
- Take parcels, requests and responses from `src/testing/builders.ts`. Don't write them by hand.
- Fake the carrier and the payment provider. Don't mock our own functions.
