---
# Test conventions by path: the rule for components, pages and hooks.
#   - Loaded by: Claude Code, when Claude reads, writes or edits a file
#     that matches `paths`, e.g. src/components/Button.test.tsx.
#   - Not before: until then it takes no room in the conversation.
#   - Claude Code removes this frontmatter, comments included,
#     before the rule reaches Claude.

# Step 3: List in `paths` the files this rule is for.
#   Why: the rule then loads only for the tests of this area.
#   - Each pattern: a folder of this area and a test file's ending.
#   - ** is any number of folders: a new sub-folder is covered too.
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
