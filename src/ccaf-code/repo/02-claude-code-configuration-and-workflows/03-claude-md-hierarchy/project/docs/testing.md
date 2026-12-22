# Testing guide

- Unit tests sit next to the code: `foo.ts` -> `foo.test.ts`.
- Use the factories in `api/test/factories.ts`; do not hand-build database rows.
- A bug fix starts with a failing test that reproduces the bug.
- Never mock the module under test; mock only its network and database boundaries.
