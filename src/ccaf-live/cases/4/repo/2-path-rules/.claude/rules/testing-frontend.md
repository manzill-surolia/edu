---
# C4.2 · Test conventions by path: one rule per area, not one CLAUDE.md
# The conventions for tests of components, pages and hooks. Claude Code loads this rule when Claude reads, writes or
# edits a file that matches a pattern in `paths`, for example src/components/Button.test.tsx, and not before.
# Claude Code removes this frontmatter, comments included, before the rule reaches Claude.

# Step 3: `paths` says which files the rule is for. Every pattern names a folder of this area and the ending of a test
# file. ** stands for any number of folders, so a test in a new sub-folder is covered too.
paths:
  - "src/components/**/*.test.tsx"
  - "src/pages/**/*.test.tsx"
  - "src/hooks/**/*.test.{ts,tsx}"
---

# Frontend tests (React Testing Library)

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
