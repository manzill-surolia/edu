---
# D3.1 · The team's standards for tests of web pages
# Claude Code loads this rule when Claude reads or edits a file that matches `paths`, and not before. A test sits next
# to its component, in many folders, and the first ** stands for all of them. Nobody has to call the rule or set it up.
# Parts: the three standards. Claude Code takes these lines off before the rule reaches Claude.
# Step 6: Standards for one kind of file go into a rule in .claude/rules/. `paths` says which files, wherever they
# are. So a test in a new folder gets the rule too, and a session that never opens a test doesn't carry it.
paths:
  - "**/*.test.ts"
  - "**/*.test.tsx"
---
# Tests of web pages

- Put every `jest.mock()` at the top of the test file.
- Test what a customer sees and does, not a component's state.
- Find elements by role or text, not by test id.
