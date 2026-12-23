---
# S2.2 · Path rules: load conventions only for matching files
# The team's rules for React components. Claude Code loads them when Claude opens a .ts or .tsx file under
# src/web/, such as src/web/ParcelCard.tsx. The braces give two endings in one pattern.
# Claude Code removes the frontmatter, these comments included, before the rule reaches Claude.
paths:
  - "src/web/**/*.{ts,tsx}"
---
# React components

- Function components with hooks. No class components.
- Colours come from `src/web/theme.ts`, never from an inline hex value.
