# Support agent

A customer support agent with four MCP tools, a refund hook and an escalation policy.

- Run any part with `python -m folder.module`, for example `python -m agent.loop`. Without `--live` it uses scripted replies.
- Run the tests with `python -m unittest` before you finish a change.
- Rules that must hold every time go in code: `hooks/` for who may act and the $500 limit, `backend/store.py` for what
  the order's data rules out. Judgement calls go in the prompt (`policies/escalation.py`).
- Only `mcp_server/` talks to `backend/` on the agent's behalf.
- Never read or print `.env`.
