---
# C4.2 · Test conventions by path: one rule per area, not one CLAUDE.md
# The conventions for tests of Sequelize models and of code that works on the database. Claude Code loads this rule
# when Claude reads, writes or edits a file that matches a pattern in `paths`, for example src/models/User.test.js, and
# not before. The first line below is the opposite of what testing-api.md asks for: never give one test file both.
# Claude Code removes this frontmatter, comments included, before the rule reaches Claude.
paths:
  - "src/models/**/*.test.js"
  - "src/db/**/*.test.js"
---

# Database tests (Sequelize)

- Never mock a model. Run the real one on SQLite in memory.
- Empty the database before each test with `sequelize.sync({ force: true })`.
- Test what the model adds: validations, hooks and associations.
- Leave out how fast the SQL is and how a transaction works inside.

```js
test("refuses an address that is not an email", async () => {
  await expect(User.create({ name: "Alice", email: "alice" })).rejects.toThrow("Invalid email");
});
```
