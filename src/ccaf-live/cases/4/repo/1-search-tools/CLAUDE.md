<!--
C4.1 · The project's memory for Claude Code: how to change a search tool's description here
What it is for: Claude Code reads this file at the start of every session in this folder, so whoever edits the tools
keeps the three descriptions apart. The exploring agent (agent/loop.py) calls the Claude API and never sees this file.
Parts: how to run, the rule for descriptions, where things go.
-->
# Code search: three tools that Claude can tell apart

Three search tools over the sample code in `codebase/teamcal`: `search_codebase` (where a name is defined),
`grep_files` (text) and `find_references` (who uses a name). Claude chooses between them by their descriptions.

- After a change run `python -m agent.explore` and `python -m unittest`.
- **The rule:** each description says its purpose, input, output, example questions and limits, and names the other
  two tools with when they are right. Every kind of question has one owner: who imports a module is a use.
- Change the three descriptions together. A claim in a description must be true: add a test that shows it.
- Never put a question from `evals/questions.json` into a description. The run would only test copying.
- The descriptions live in `mcp_server/tool_descriptions.py` only. Don't repeat them here, in a rule or in a skill.
- `codebase/` is sample code to search in. If you change it, change the places in `evals/questions.json` too.
- Never read or print `.env`.
