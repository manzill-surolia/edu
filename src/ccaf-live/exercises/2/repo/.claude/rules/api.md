---
# The team's API conventions, for handlers in src/api/ only.
#   - Loaded by: Claude Code, the first time Claude reads or edits a file
#     there; it stays for the rest of the session.
#   - Parts: how a handler checks its input, returns an error, stays thin.
#   - Claude Code removes the frontmatter, these comments included.
# Step 1: Create .claude/rules/ files with YAML frontmatter glob patterns for different code areas.
#
#   A rule file is a few lines of conventions that Claude Code adds to Claude's context. With a glob in its `paths`, these API conventions load only once Claude works on a handler in src/api/, so a session spent on the booking form never carries them; privacy.md has no paths, so it loads in every session, like CLAUDE.md.
#
#   Good practice: put the conventions for one code area in a .claude/rules/ file with paths, so Claude gets them only when it works on those files.
#   Bad practice: putting every area's conventions in CLAUDE.md: they all load in every session and fill Claude's context with rules the task never needs.
#
#   So api.md names its code area in `paths`, and testing.md does the same for test files with ["**/*.test.*"]; checks/rule_loading.py reads each rule's paths with read_frontmatter(path).
# paths: ["src/api/**/*"] for API conventions: every file under src/api/, at any depth, as matches(pattern, file) in checks/rule_loading.py works it out.
paths: ["src/api/**/*"]
---

# API conventions

- Check every request with the zod schema in the same file before using it.
- Errors return `{ code, message }`. Never send a stack trace to the caller.
- Handlers stay thin: nights and prices come from `src/lib`, never worked out here.
