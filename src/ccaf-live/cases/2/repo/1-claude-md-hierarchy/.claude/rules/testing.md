---
# Path rule: the test standards, for every test file in any folder.
#   - Loaded by: Claude Code, when Claude reads or edits a file that
#     matches paths, for example src/components/UserCard.test.tsx.
#   - Until then it takes no room in the conversation.
#   - Claude Code removes this frontmatter, comments too, before Claude.

#   Good practice: put a convention for one kind of file in .claude/rules/ with paths such as **/*.test.tsx, so the model gets it when it opens a matching file in any folder.

#   Bad practice: copying the same rules into a CLAUDE.md in every test folder: the copies drift apart, and a new test folder gets none.

# Step 6:

paths: ["**/*.test.tsx", "**/*.test.ts", "**/*.spec.js"]
---

# Tests

- Cover the success path, the error path and the edge cases.
- Name a test after the behaviour, such as "shows the user's name".
- Test what a user or caller sees, not how the code does it.
- Keep at least 80% of the lines of every file covered.
