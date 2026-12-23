# Expense agent

An agent that looks up expense claims, pays back those up to $500 and sends larger ones to a manager.

- Run any part with `python -m folder.module`, for example `python -m agent.loop`. Without `--live` it uses scripted replies.
- Run the tests with `python -m unittest` before you finish a change.
- Rules that must hold every time go in `hooks/`. Guidance for Claude goes in the tool descriptions and `agent/prompts.py`.
- Run the agent with the tools of `agent/wiring.py`, never with the bare `call_tool`: that one has no payment hook.
- A new failure gets a category in `mcp_server/errors.py`, never a plain "failed".
- Never read or print `.env`.
