---
# E2.2 · Rules that load only for matching files
# The one rule that is NOT scoped. This frontmatter holds only comments and no paths on purpose:
# Claude Code loads the rule at the start of every session, like CLAUDE.md, because a log line can be
# written in any file. The line below keeps guests' names, emails and phone numbers out of the logs.
---
# Guest privacy

- Never write a guest's name, email or phone number to a log.
