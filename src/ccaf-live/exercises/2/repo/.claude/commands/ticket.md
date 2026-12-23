---
# E2.1 · A project CLAUDE.md that reaches the whole team
# A team command: it is in git like CLAUDE.md, so Alice, Ben and Carla all have /ticket.
# Type /ticket PW-31. Arguments count from 0, so $0 below becomes the first word after the name.
# allowed-tools pre-approves the tracker's get_ticket tool (from .mcp.json), so it runs without asking;
# every other tool still follows your permissions, and nothing here blocks one.
# The text under the frontmatter is the prompt Claude gets. These comment lines don't reach Claude.
description: Read a Pinewood ticket, find the files it touches and say whether to plan first
argument-hint: "[ticket id]"
allowed-tools: mcp__tracker__get_ticket
---
Get ticket $0 with the tracker's get_ticket tool.

1. Find every file in `src/` and `package.json` that the ticket touches. Read them, but change nothing.
2. Count the approaches that would all be correct. If there is more than one, name each in one line.
3. Recommend plan mode for several files or several approaches, and direct execution for one small,
   clear change. Say why in one sentence.

Reply in at most six lines: the ticket, the files, the approaches and the mode.
