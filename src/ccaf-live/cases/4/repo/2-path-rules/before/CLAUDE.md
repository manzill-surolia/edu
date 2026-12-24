<!--
C4.2 · The old CLAUDE.md: the test conventions of all three areas in one file
What it is for: the "before" of this case study. checks/which_rules.py reads it as if it were the project's CLAUDE.md.
Claude Code loads a project's CLAUDE.md at the start of every session, so all of this was there for every test file.
Parts: the app, then one section per area. The sections now live in .claude/rules/, word for word.
-->
# Gym app

The web app of a gym, grown over years. React with TypeScript in `src/components`, `src/pages` and `src/hooks`;
Express in `src/api`, `src/routes` and `src/middleware`; Sequelize in `src/models` and `src/db`.

- A test sits beside the file it tests: `Button.tsx` and `Button.test.tsx`.
- Frontend code uses `import`, the rest uses `require`.
- Never read or print `.env`.

## Frontend tests (React Testing Library)

- Test what a user sees and does. Leave out state, props and snapshots.
- Render the real component. Find elements with `screen.getByRole()`, not with `container.querySelector()`.
- Act with `userEvent`, not with `fireEvent`: it does what a real click or key press does.
- Mock the hook or request that loads the data, at the top of the file.

```tsx
test("calls onClick when a user clicks it", async () => {
  const onClick = jest.fn();
  render(<Button onClick={onClick}>Save</Button>);
  await userEvent.setup().click(screen.getByRole("button", { name: "Save" }));
  expect(onClick).toHaveBeenCalledTimes(1);
});
```

## API tests (supertest and Jest)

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

## Database tests (Sequelize)

- Never mock a model. Run the real one on SQLite in memory.
- Empty the database before each test with `sequelize.sync({ force: true })`.
- Test what the model adds: validations, hooks and associations.
- Leave out how fast the SQL is and how a transaction works inside.

```js
test("refuses an address that is not an email", async () => {
  await expect(User.create({ name: "Alice", email: "alice" })).rejects.toThrow("Invalid email");
});
```
