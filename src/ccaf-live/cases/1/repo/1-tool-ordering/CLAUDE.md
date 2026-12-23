<!--
C1.1 · The project's memory for Claude Code: the "verify first" rule
What it is for: Claude Code reads this file at the start of every session in this folder, so a change to the
agent keeps the rule. It is guidance for the person or model who edits the code; it enforces nothing.
What enforces the rule at run time: hooks/verify_first.py. Parts: how to run, the rule, where each thing goes.
-->
# Support agent: verify first

A support agent with three tools. A hook makes sure nobody's order is read or refunded before `get_customer`
has verified who is writing.

- Run it with `python -m agent.loop` (scripted replies) and test it with `python -m unittest` before you finish a change.
- **The rule:** `lookup_order` and `process_refund` run only for the customer `get_customer` matched by email in
  this conversation. A name, or a customer id in the message, verifies nobody.
- The rule lives in `hooks/verify_first.py` and is registered in `agent/options.py`. Don't move it into the
  prompt or a tool description: those make the order likely, the hook makes it certain.
- A new tool that reads or changes a customer's data goes into `GUARDED` in `agent/options.py`, with a test in
  `tests/test_verify_first.py`.
- A denial's reason must name the call to make first, so the agent can recover by itself.
- Only `mcp_server/tools.py` talks to `backend/`. Never read or print `.env`.
