<!--
  Scope: local (./CLAUDE.local.md). Personal to you AND to this project. Gitignored.
  Loaded after the project file, so for this project it is the most specific scope
  you control.
-->

# My setup for this repo

- My Postgres runs in Docker on port 5433, not 5432. Use `DATABASE_URL=postgres://localhost:5433/shop`.
- I am working on the checkout refactor on branch `feat/checkout-v2`; keep changes inside `api/checkout/`.
