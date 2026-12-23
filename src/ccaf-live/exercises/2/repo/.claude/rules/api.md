---
# E2.2 · Rules that load only for matching files
# The team's API conventions, for handlers in src/api/ only. Claude Code adds this rule to the context the
# first time Claude reads or edits a file there, and keeps it for the rest of the session.
# The list below the frontmatter says how a handler checks its input, returns an error and stays thin.
# Claude Code removes the frontmatter, these comments included, before the rule reaches Claude.
# Step 1: `paths` makes the rule wait until Claude works on a file in src/api. privacy.md has none,
# so it loads at the start of every session, like CLAUDE.md.
paths: ["src/api/**/*"]
---

# API conventions

- Check every request with the zod schema in the same file before using it.
- Errors return `{ code, message }`. Never send a stack trace to the caller.
- Handlers stay thin: nights and prices come from `src/lib`, never worked out here.
