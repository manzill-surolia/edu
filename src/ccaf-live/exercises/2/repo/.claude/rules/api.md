---
# The team's API conventions, for handlers in src/api/ only.
#   - Loaded by: Claude Code, the first time Claude reads or edits a file
#     there; it stays for the rest of the session.
#   - Parts: how a handler checks its input, returns an error, stays thin.
#   - Claude Code removes the frontmatter, these comments included.

#   Good practice: put the conventions for one code area in a .claude/rules/ file with paths, so the model gets them only when it works on those files.

#   Bad practice: putting every area's conventions in CLAUDE.md: they all load in every session and fill the model's context with rules the task never needs.

# Step 1:

paths: ["src/api/**/*"]
---

# API conventions

- Check every request with the zod schema in the same file before using it.
- Errors return `{ code, message }`. Never send a stack trace to the caller.
- Handlers stay thin: nights and prices come from `src/lib`, never worked out here.
