---
paths: ["src/api/**/*"]
---

# API conventions

- Check every request with the zod schema in the same file before using it.
- Errors return `{ code, message }`. Never send a stack trace to the caller.
- Handlers stay thin: date and price rules live in `src/lib`.
