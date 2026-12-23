---
paths: ["src/api/**/*"]
---
# API handlers

- Handlers are async and return `{ data }` or `{ error: { code, message } }`.
- Validate the body with a zod schema before you use it.
