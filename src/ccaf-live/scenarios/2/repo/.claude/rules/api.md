---
# The team's rules for API handlers.
# Loaded by: Claude Code, when Claude opens a file under src/api/
#   or a webhook.ts anywhere under src/.
# The second pattern catches a handler in another folder,
#   such as src/refunds/webhook.ts.
# Claude Code removes the frontmatter, these comments included,
#   before the rule reaches Claude.
paths: ["src/api/**/*", "src/**/webhook.ts"]
---
# API handlers

- Handlers are async and send `{ data }` when they succeed.
- Check the request with a zod schema before you use it.
- Every new endpoint gets an entry in `src/api/openapi.yaml`.
