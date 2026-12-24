<!--
The shape of one log line.
  - Loaded by: coding-standards.md imports it (hop 2), so it loads
    at launch too.
  - Not a CLAUDE.md: the docs don't promise to strip this comment,
    so it is counted as loaded.
-->
# Log format

- One JSON object per line with `level`, `event` and `parcelId`. `src/shared/log.ts` writes it.
- `event` is a fixed name such as `order.created`, never a sentence.
