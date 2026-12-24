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
# Step 6: Split large CLAUDE.md files into topic-specific rule files: the test standards go into this rule.
#
#   A monolithic CLAUDE.md holds every topic and loads whole into every session, so the three standards for tests would ride along even when Claude only edits a SQL query. A focused topic-specific file holds one topic, here tests of web pages, and its `paths` say which files it is for.
#
#   Good practice: split a big CLAUDE.md into topic rule files in .claude/rules/ with paths:, so each topic loads only when Claude works on the files it is about.
#   Bad practice: keeping every topic in one CLAUDE.md: the test standards load even when Claude edits a SQL query, using context on rules that don't apply.
#
#   So the test standards have this file of their own in .claude/rules/, in git, and it loads when Claude opens a test in any folder: Session.open_file(path) loads it when fits(globs, path) says the file matches.
# The patterns: every .test.ts and .test.tsx file, in any folder, so a test in a new folder gets the rule too.
paths:
  - "**/*.test.ts"
  - "**/*.test.tsx"
---

# Tests of web pages

- Put every `jest.mock()` at the top of the test file.
- Test what a customer sees and does, not a component's state.
- Find elements by role or text, not by test id.
