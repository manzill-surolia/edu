---
# S2.2 · Path rules: load conventions only for matching files
# Rules that hold for every file. This rule has no paths on purpose, so Claude Code loads it at the start of
# every session, like CLAUDE.md. Keep it short: it costs context in every session.
# This frontmatter holds only comments, and Claude Code removes it before the rule reaches Claude.
---
# Security

- Never log a customer's address or phone number.
- Secrets come from the environment, never from a file in git.
