# backend · The system behind the tools

| File | What it does |
| --- | --- |
| `expenses.py` | Claims, payments and tickets in memory. `OUTAGES` makes the next calls time out, to try the error path |

| Claim | Good for testing |
| --- | --- |
| `EX-204` | $84.50 with a receipt: can be paid |
| `EX-211` | $64.00 without a receipt: policy says no |
| `EX-215` | $1,240.00: needs a manager |
| `EX-220` | $500.00: exactly at the limit, can be paid |
| `EX-301` | Belongs to another employee: no access |

A real project would call its own expense system here. Claude never reaches this folder directly: its calls go through `mcp_server/`.
