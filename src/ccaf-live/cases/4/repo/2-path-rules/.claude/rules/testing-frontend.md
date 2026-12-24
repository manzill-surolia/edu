---
# Test conventions by path: the rule for components, pages and hooks.
#   - Loaded by: Claude Code, when Claude reads, writes or edits a file
#     that matches `paths`, e.g. src/components/Button.test.tsx.
#   - Not before: until then it takes no room in the conversation.
#   - Claude Code removes this frontmatter, comments included,
#     before the rule reaches Claude.

#   Good practice: Put conventions that apply to only some files in a .claude/rules/ file with a paths list of glob patterns, so Claude Code loads them only for those files.

#   Bad practice: Copying a CLAUDE.md into each folder an area spans: the copies drift apart, and a folder added later gets none.

# Step 3:

paths:
  # Components: Button.test.tsx, and a test in any sub-folder of src/components.
  - "src/components/**/*.test.tsx"
  # Pages: ** also covers a folder that doesn't exist yet, such as src/pages/settings.
  - "src/pages/**/*.test.tsx"
  # Hooks: {ts,tsx} takes both endings, as a hook test can be .ts, like useUser.test.ts, or .tsx.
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
