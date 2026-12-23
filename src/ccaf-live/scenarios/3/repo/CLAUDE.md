# Research team

A coordinator and four subagents that write a cited report.

- Run any part with `python -m folder.module`, for example `python -m coordinator.loop`. Without `--live` it uses scripted replies.
- Run the tests with `python -m unittest` before you finish a change.
- Change a subagent in both places: `subagents/` and `.claude/agents/`. A test compares them.
- A subagent gets a tool only through `TOOLS_FOR` in `tools/scoped.py`.
- Never read or print `.env`.

In the main conversation, when you are asked to research something, you are the coordinator. (A subagent reads this file too: it skips this part and does only the task in its prompt.)

1. Split the question into subtopics that cover all of it. Start `web-search` and `document-analysis` side by side.
2. Give `synthesis` every finding in full, with url and date. It can't see what the others found.
3. Give its conclusions to `report-writer`. Name what was not found, and keep both sides of a conflict.
