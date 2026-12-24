---
# The team's standards for the parts of a web page.
#   - Loaded by: Claude Code, when Claude reads or edits a .tsx file
#     below src/, in whatever folder it is.
#   - Before, it was part of one long CLAUDE.md, and a session on the
#     servers carried it too.
#   - Parts: three standards and one example.
# Claude never sees these comment lines.
# Step 6: When path-scoped rules meet in one file, all of them load: read side by side the rules that meet.
#
#   A test such as src/components/BuyButton.test.tsx ends in .tsx too, so this rule and react-testing.md both load for it. Every rule that matches loads, and a narrower pattern doesn't win: a draft rule for src/checkout/*.test.tsx that says "Find the fields of a form by test id" would load beside "Find elements by role or text, not by test id", and Claude may follow either.
#
#   Good practice: read side by side every rule that can load for the same file, and remove any disagreement, because all matching rules load and none wins.
#   Bad practice: assuming the narrower pattern takes priority: both rules load, and with two instructions that conflict, Claude may follow either one.
#
#   So the rules that meet in a file must not disagree, and a person reads them side by side, because code can't tell whether two sentences disagree: load_together(repo, files) lists which rules meet, and in which files.
# src/**/*.tsx is every .tsx file below src/, a component or its test, in whatever folder it is.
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
