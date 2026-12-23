<!--
C1.3 · The project's memory for Claude Code: how to change the case facts here
What it is for: Claude Code reads this file at the start of every session in this folder, so whoever edits the agent
keeps the facts exact. It is not for the support agent: that one calls the Claude API, which never sees this file.
The agent's own instructions are in agent/prompts.py. Parts: how to run, the rules for facts, where things go.
-->
# Support agent: case facts that a recap can't lose

A support agent whose old messages are replaced by a recap. Exact values travel next to the recap, in a
`<case_facts>` block.

- Run it with `python -m agent.conversation` (scripted replies) and test it with `python -m unittest` before you finish a change.
- **The rule:** a fact is copied by code from a tool's result. Never from Claude's words, a recap, the customer's
  message or the input of a call.
- A new field goes into `KEEP` in `facts/case_facts.py`. If the last reply has to name it, add it to `MUST_SAY` too,
  and add a test to `tests/test_case_facts.py`.
- A failed call is saved as failed. Never save a value for it, and never leave it out.
- `system` and `TOOLS` stay the same for a whole conversation. Changed facts are added at the end of the messages;
  a message that was sent is never edited. Newer Claude models refuse the request otherwise.
- The last reply goes through `closing_reply()` in `facts/closing.py`. Don't send one around it.
- Only `mcp_server/tools.py` talks to `backend/`. Never read or print `.env`.
