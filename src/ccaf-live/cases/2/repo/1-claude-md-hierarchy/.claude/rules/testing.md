---
# Path rule: the test standards, for every test file in any folder.
#   - Loaded by: Claude Code, when Claude reads or edits a file that
#     matches paths, for example src/components/UserCard.test.tsx.
#   - Until then it takes no room in the conversation.
#   - Claude Code removes this frontmatter, comments too, before Claude.

# Step 6: Match the test files by a glob, in whatever folder they are.
#   Why: tests sit beside the code in many folders; one rule covers all.
#   - A glob follows the kind of file, not the folder.
paths: ["**/*.test.tsx", "**/*.test.ts", "**/*.spec.js"]
---

# Tests

- Cover the success path, the error path and the edge cases.
- Name a test after the behaviour, such as "shows the user's name".
- Test what a user or caller sees, not how the code does it.
- Keep at least 80% of the lines of every file covered.
