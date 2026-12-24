<!--
C4.3 · The project's memory for Claude Code: how this agent's loop may end
What it is for: Claude Code reads this file at the start of every session in this folder, so whoever edits the loop keeps
the rule. The exploring agent itself calls the Claude API and never sees this file.
Parts: how to run, the rule for the loop, what else to keep, where things go.
-->
# Codebase explorer: stop_reason ends the loop

An agent that answers questions about the sample code in `codebase/boxoffice/` with Grep, Glob and Read.

- After a change run `python -m agent.explorer` (scripted replies) and `python -m unittest`.
- **The rule:** in `agent/explorer.py` only `stop_reason` decides if the loop goes on. Never look for a word in Claude's
  text, count its tool calls or compare its searches to find the end.
- Whatever ends without `end_turn` and a text is unfinished, and `report()` says so. `MAX_ROUNDS` is a safety net: don't
  lower it to make runs shorter.
- Every `tool_use` block gets one `tool_result`, all in one user message. Only add to `messages`; never change what is
  already in it, nor `system` or `tools`, during a run.
- What `agent/normalizer.py` cuts, it must name, with the call that shows the rest.
- How to explore is written once, in `.claude/rules/codebase-exploration.md`. It is also the agent's system prompt.
- `before/` keeps the old loops with their bugs, on purpose. Don't repair them.
- If you change `codebase/`, check `evals/login_flow.json`. Never read or print `.env`.
