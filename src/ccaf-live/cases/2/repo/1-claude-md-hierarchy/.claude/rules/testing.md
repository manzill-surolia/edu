---
# C2.1 · Path rule: the test standards, for every test file in any folder
# Claude Code loads this rule when Claude reads or edits a file that matches paths, for example
# src/components/UserCard.test.tsx. Until then it takes no room in the conversation.
# Claude Code removes this frontmatter, comments included, before the rule reaches Claude.

# Step 6: Tests sit beside the code, in many folders. A glob follows the kind of file, so one rule is enough.
paths: ["**/*.test.tsx", "**/*.test.ts", "**/*.spec.js"]
---

# Tests

- Cover the success path, the error path and the edge cases.
- Name a test after the behaviour, such as "shows the user's name".
- Test what a user or caller sees, not how the code does it.
- Keep at least 80% of the lines of every file covered.
