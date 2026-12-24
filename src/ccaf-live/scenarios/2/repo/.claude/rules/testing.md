---
# The team's rules for test files.
# Loaded by: Claude Code, when Claude opens a file that matches paths,
#   such as src/api/orders.test.ts or src/web/ParcelCard.test.tsx,
#   and not before.
# Claude Code removes the frontmatter, these comments included,
#   before the rule reaches Claude.
# Step 1: Use YAML frontmatter paths fields containing glob patterns, so this rule loads for test files in any folder.
#
#   Parcelo's tests sit next to the code they test, src/api/orders.test.ts beside the order handler and src/web/ParcelCard.test.tsx beside the card, so no single folder holds them all. A glob such as **/*.test.* matches a test file in any folder, at any depth, and the rule loads only when Claude opens one.
#
#   Good practice: scope a rule with a paths glob such as **/*.test.*, so it reaches Claude for every matching file wherever it sits, including in folders added later.
#   Bad practice: scoping a test rule to one folder, such as src/api/**: test files elsewhere never bring it, and Claude writes those tests without the team's rules.
#
#   So paths lists that one glob, and it is the only field Claude Code reads from a rule; checks/path_rules.py reads it with read_rule(path) and checks a file against it with matches(pattern, path).
# One glob for every test file: ** crosses any number of folders, so matches("**/*.test.*", path) holds for a test anywhere.
paths:
  - "**/*.test.*"
---

# Test files

- One behaviour per test. Name it after the behaviour: "rejects a past delivery date".
- Take parcels, requests and responses from `src/testing/builders.ts`. Don't write them by hand.
- Fake the carrier and the payment provider. Don't mock our own functions.
