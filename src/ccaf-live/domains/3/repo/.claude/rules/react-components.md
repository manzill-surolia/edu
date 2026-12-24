---
# The team's standards for the parts of a web page.
#   - Loaded by: Claude Code, when Claude reads or edits a .tsx file
#     below src/, in whatever folder it is.
#   - Before, it was part of one long CLAUDE.md, and a session on the
#     servers carried it too.
#   - Parts: three standards and one example.
# Claude never sees these comment lines.
# Step 6: Read side by side the rules that meet in one file.
#   Why: all matching rules load; a narrower pattern doesn't win.
#   - A test ends in .tsx too, so this and react-testing.md both load.
#   - So the two must not disagree.
paths:
  - "src/**/*.tsx"
---
# Components

- Components are functions with hooks, never classes.
- Every component has an interface for its props.
- A component calls the API through `src/shared/`, never with `fetch`.

```tsx
interface BuyButtonProps {
  isbn: string;
  title: string;
}

export function BuyButton({ isbn, title }: BuyButtonProps) { ... }
```
