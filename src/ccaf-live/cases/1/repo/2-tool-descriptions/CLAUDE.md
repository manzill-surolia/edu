<!--
C1.2 · The project's memory for Claude Code: how to change a tool's description here
What it is for: Claude Code reads this file at the start of every session in this folder, so whoever edits the tools
keeps the descriptions clear. It is not for the support agent: that one calls the Claude API, which never sees this
file. The agent's own rules are in agent/prompts.py. Parts: how to run, the rule for descriptions, where things go.
-->
# Support agent: two order look-ups that Claude can tell apart

A support agent with two tools: `lookup_order` (one order) and `lookup_customer_order_history` (a long list).
Claude chooses between them by their descriptions.

- After a change to a description run `python -m evals.audit`, then `python -m evals.compare` and `python -m unittest`.
- **The rule:** every description says five things: its input (each required field by name), what it "Returns",
  "Use it when", an example message in quotes, and the other tool's name with when that one is right.
- Change the two descriptions together. Each one is only as clear as its difference from the other.
- Claude sees `name`, `description` and `input_schema`. What a call returns or costs goes in the description:
  the Claude API has no field for it.
- What to do when neither tool fits goes in `agent/prompts.py`, not in a description.
- A new kind of request goes into `evals/requests.json` with the tool it needs. Never copy one into the prompt.
- Only `mcp_server/lookups.py` talks to `backend/`. Never read or print `.env`.
