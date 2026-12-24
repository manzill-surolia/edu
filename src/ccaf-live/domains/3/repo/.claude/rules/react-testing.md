---
# The team's standards for tests of web pages.
#   - Loaded by: Claude Code, when Claude reads or edits a file
#     that matches `paths`, and not before.
#   - A test sits next to its component, in many folders;
#     the first ** stands for all of them.
#   - Nobody has to call the rule or set it up.
#   - Parts: the three standards.
# Claude Code takes these lines off before the rule reaches Claude.
# Step 6: Put the standards for one kind of file into a rule with `paths`.
#   Why: the rule follows that kind of file into every folder.
#   - A test in a new folder gets the rule too.
#   - A session that never opens a test doesn't carry it.
paths:
  - "**/*.test.ts"
  - "**/*.test.tsx"
---
# Tests of web pages

- Put every `jest.mock()` at the top of the test file.
- Test what a customer sees and does, not a component's state.
- Find elements by role or text, not by test id.
