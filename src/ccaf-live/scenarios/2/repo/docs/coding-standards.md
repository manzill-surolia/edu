<!-- S2.1 · CLAUDE.md levels and imports: what loads, in which order
The team's code style: exports, dates and log lines. CLAUDE.md imports this file (hop 1), so it loads at launch.
It imports log-format.md in turn (hop 2).
Not a CLAUDE.md: the docs don't promise to strip this comment, so it is counted as loaded. -->
# Coding standards

- Named exports only.
- Dates are stored in UTC and formatted in the browser.
- Log lines follow @log-format.md
