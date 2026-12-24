# backend · The systems behind the tools

| File | What it does |
| --- | --- |
| `store.py` | Customers, orders, refunds and tickets in memory, and the demo's date (`TODAY`). `OUTAGES` makes the next call time out, to try the error path |

This folder stands in for your backend systems: a real project would call its order and ticket systems here. The agent never touches this folder directly: every call goes through `mcp_server/`. The full agent and the MCP server put `hooks/` in front of every call. The runs of `agent/loop.py`, `mcp_server/server.py` and `policies/escalation.py` leave it out, to show one part at a time.

| Refund rule | Who holds it |
| --- | --- |
| The order is the customer's own, is delivered, within 30 days of delivery, and no more than its total is paid back | `store.py` |
| The customer is verified, at most $500 per order | `hooks/refund_guard.py` |
