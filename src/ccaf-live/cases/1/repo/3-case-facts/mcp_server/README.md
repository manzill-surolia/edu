# mcp_server · The five tools

| File | Exam page | What it does |
| --- | --- | --- |
| `tools.py` | C1.3 | The tool definitions Claude reads (`TOOLS`) and the code that runs a call (`call_tool`) |

| Tool | Returns | Who does the work |
| --- | --- | --- |
| `get_customer` | customer_id, name, email | |
| `lookup_order` | status, due date, tracking number, total and more, as they are now | |
| `check_billing` | the amount charged, the overcharge (0 when the charge is right), the reason | |
| `process_refund` | the refund's reference, amount and status | the agent |
| `escalate_to_human` | the ticket's reference and the team | a person |

A failed call returns `isError` and a sentence that says what was not done.

**Remember:** a result with exact fields can be copied by code. A result in prose would have to be interpreted first.
