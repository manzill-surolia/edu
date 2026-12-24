---
# C4.2 · Test conventions by path: one rule per area, not one CLAUDE.md
# The conventions for tests of routes and middleware. Claude Code loads this rule when Claude reads, writes or edits a
# file that matches a pattern in `paths`, for example src/api/routes/users.test.js, and not before.
# Three patterns, because this old app has its API code in three folders. One rule covers them all.
# Claude Code removes this frontmatter, comments included, before the rule reaches Claude.
paths:
  - "src/api/**/*.test.js"
  - "src/routes/**/*.test.js"
  - "src/middleware/**/*.test.js"
---

# API tests (supertest and Jest)

- Test the HTTP contract with `supertest`: status code, headers and body.
- Mock the models. An API test never opens a database.
- Test the good answers (200, 201) and the errors (400, 401, 500).
- Clear the mocks before each test with `jest.clearAllMocks()`.

```js
test("answers 400 when limit is not a number", async () => {
  const res = await request(app).get("/users?limit=abc");
  expect(res.status).toBe(400);
  expect(res.body).toHaveProperty("error");
});
```
