---
# The team's standards for tests of web pages.
#   - Loaded by: Claude Code, when Claude reads or edits a file
#     that matches `paths`, and not before.
#   - Test files spread throughout a codebase, each next to its
#     component; the first ** stands for all of those folders.
#   - Glob-pattern rules suit conventions that span multiple
#     directories: a folder's CLAUDE.md reaches only its own folder.
#   - Nobody has to call the rule or set it up.
#   - Parts: the three standards.
# Claude Code takes these lines off before the rule reaches Claude.

#   Good practice: split a big CLAUDE.md into topic rule files in .claude/rules/ with paths:, so each topic loads only when Claude Code works on the files it is about.

#   Bad practice: keeping every topic in one CLAUDE.md: the test standards load even when Claude Code edits a SQL query, using context on rules that don't apply.

# Step 6:

paths:
  - "**/*.test.ts"
  - "**/*.test.tsx"
---

# Tests of web pages

- Put every `jest.mock()` at the top of the test file.
- Test what a customer sees and does, not a component's state.
- Find elements by role or text, not by test id.
