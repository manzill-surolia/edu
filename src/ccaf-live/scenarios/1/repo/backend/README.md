# backend · The systems behind the tools

| File | What it does |
| --- | --- |
| `store.py` | Customers, orders, refunds and tickets in memory. `OUTAGES` makes the next call time out, to try the error path |

A real project would call its order and ticket systems here. The agent never touches this folder directly: every call goes through `mcp_server/`. The full agent and the MCP server put `hooks/` in front of every call. The runs of S1.1, S1.2 and S1.4 leave it out, to show one part at a time.

| Refund rule | Who holds it |
| --- | --- |
| The order is the customer's own, is delivered, and no more than its total is paid back | `store.py` |
| The customer is verified, at most $500 per order | `hooks/refund_guard.py` |
| Within 30 days of delivery | The agent judges it from the policy: it depends on today's date, which only the prompt knows here |
