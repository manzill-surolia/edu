---
# Step 1: `paths` makes the rule wait until Claude works on a file in src/api. privacy.md has none,
# so it loads at the start of every session, like CLAUDE.md.
paths: ["src/api/**/*"]
---

# API conventions

- Check every request with the zod schema in the same file before using it.
- Errors return `{ code, message }`. Never send a stack trace to the caller.
- Handlers stay thin: nights and prices come from `src/lib`, never worked out here.
