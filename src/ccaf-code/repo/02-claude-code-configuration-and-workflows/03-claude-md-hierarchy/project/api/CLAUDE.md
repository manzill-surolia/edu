<!--
  Scope: subdirectory (api/CLAUDE.md). Loaded on demand, when Claude reads a file in
  api/. More specific than the project file, so where they differ, follow this one.
-->

# API conventions

- Validate every request body with the zod schema in `api/schemas/` before touching the database.
- Return errors through `httpError(status, code, message)`. Never send a stack trace to the client.
- New endpoints need an entry in `api/openapi.yaml` in the same change.
- List endpoints paginate with `?cursor=` and cap `limit` at 100.
