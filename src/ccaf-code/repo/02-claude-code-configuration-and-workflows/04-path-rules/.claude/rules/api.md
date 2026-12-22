---
paths:
  - "src/api/**/*.ts"
  - "src/middleware/**/*.ts"
---
<!--
  Path-scoped rule. The `paths:` frontmatter makes this file load only when Claude
  reads a file matching one of the globs. A session that only touches the web client
  never pays for these lines. Without `paths:`, the rule would load at start-up.
-->

# API conventions

- Validate input with the zod schema from `src/api/schemas/` before any database call.
- Errors go through `httpError(status, code, message)`; never return a raw `Error`.
- Add every new endpoint to `openapi.yaml` in the same change.
