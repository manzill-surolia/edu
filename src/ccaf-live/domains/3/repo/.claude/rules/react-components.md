---
# The team's standards for the parts of a web page.
#   - Loaded by: Claude Code, when Claude reads or edits a .tsx file
#     below src/, in whatever folder it is.
#   - Before, it was part of one long CLAUDE.md, and a session on the
#     servers carried it too.
#   - Parts: three standards and one example.
# Claude never sees these comment lines.

#   Good practice: read side by side every rule that can load for the same file, and remove any disagreement, because all matching rules load and none wins.

#   Bad practice: assuming the narrower pattern takes priority: both rules load, and with two instructions that conflict, the model may follow either one.

# Step 6:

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
