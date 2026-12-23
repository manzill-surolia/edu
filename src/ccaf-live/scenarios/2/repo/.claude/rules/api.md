---
# The second pattern catches a handler that sits in another folder, such as src/refunds/webhook.ts.
paths: ["src/api/**/*", "src/**/webhook.ts"]
---
# API handlers

- Handlers are async and send `{ data }` when they succeed.
- Check the request with a zod schema before you use it.
- Every new endpoint gets an entry in `src/api/openapi.yaml`.
