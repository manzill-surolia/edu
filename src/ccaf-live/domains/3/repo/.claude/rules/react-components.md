---
# D3.3 · The team's standards for the parts of a web page
# Claude Code loads this rule when Claude reads or edits a .tsx file below src/, in whatever folder it is. Before, it was
# a part of one long CLAUDE.md, and a session on the servers carried it too.
# Parts: three standards and one example. Claude never sees these comment lines.
# Step 6: A test ends in .tsx too, so this rule and react-testing.md both load for it. All rules that match load, and
# a narrower pattern doesn't win. So read rules that meet in one file side by side: they must not disagree.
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
