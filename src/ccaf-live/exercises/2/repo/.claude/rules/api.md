---
# The team's API conventions, for handlers in src/api/ only.
#   - Loaded by: Claude Code, the first time Claude reads or edits a file
#     there; it stays for the rest of the session.
#   - Parts: how a handler checks its input, returns an error, stays thin.
#   - Claude Code removes the frontmatter, these comments included.
# Step 1: Scope the rule with `paths` to the files in src/api.
#   Why: a session that never touches a handler doesn't carry these lines.
#   - privacy.md has no paths, so it loads at the start of every
#     session, like CLAUDE.md.
paths: ["src/api/**/*"]
---

# API conventions

- Check every request with the zod schema in the same file before using it.
- Errors return `{ code, message }`. Never send a stack trace to the caller.
- Handlers stay thin: nights and prices come from `src/lib`, never worked out here.
