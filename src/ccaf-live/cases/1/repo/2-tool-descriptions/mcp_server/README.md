# mcp_server · The two order look-ups

| File | Exam page | What it does |
| --- | --- | --- |
| `order_tools.py` | C1.2 | The definitions Claude reads: `BEFORE` (vague) and `AFTER` (clear), with the same names and inputs |
| `lookups.py` | C1.2 | The code that runs a call (`call_tool`) and counts the orders in a result (`orders_in`) |

| Tool | Input | Returns |
| --- | --- | --- |
| `lookup_order` | `verified_customer_id`, `order_id` | One order, with items and tracking number |
| `lookup_customer_order_history` | `verified_customer_id`, `limit_months` (optional) | Every order of the last 12 months, four fields each |

| Every description in `AFTER` says | In these words |
| --- | --- |
| What goes in | the required fields by name |
| What comes back, and what it costs | "Returns ..." |
| When to use it | "Use it when ..." |
| A message it is for | `for example "Where is order O-12345?"` |
| When the other tool is right | "Do not use it for ...: that is lookup_customer_order_history" |

`call_tool` returns results in MCP's shape (`content` and `isError`), so an MCP server could offer the same two tools.

**Remember:** a wrong pick returns no error. Both tools answer; only one of them answers the question.
