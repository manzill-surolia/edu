---
# Path rule: the test standards, for every test file in any folder.
#   - Loaded by: Claude Code, when Claude reads or edits a file that
#     matches paths, for example src/components/UserCard.test.tsx.
#   - Until then it takes no room in the conversation.
#   - Claude Code removes this frontmatter, comments too, before Claude.

# Step 6: Use glob patterns in path-specific rules to apply conventions to files by type regardless of directory location.
#
#   The tests sit beside the code in three folders, src/components, src/api and src/reports, so a CLAUDE.md per folder would mean three copies; one rule that matches every test file covers them all.
#
#   Good practice: put a convention for one kind of file in .claude/rules/ with paths such as **/*.test.tsx, so Claude gets it when it opens a matching file in any folder.
#   Bad practice: copying the same rules into a CLAUDE.md in every test folder: the copies drift apart, and a new test folder gets none.
#
#   The rule loads only when Claude opens a file its paths match, as the audit works out: on_open(machine, opened) tries each pattern with matches(pattern, path).
# Each pattern is quoted, so YAML keeps the * as text; **/ lets it match a test file in any folder, such as src/components/UserCard.test.tsx.
paths: ["**/*.test.tsx", "**/*.test.ts", "**/*.spec.js"]
---

# Tests

- Cover the success path, the error path and the edge cases.
- Name a test after the behaviour, such as "shows the user's name".
- Test what a user or caller sees, not how the code does it.
- Keep at least 80% of the lines of every file covered.
