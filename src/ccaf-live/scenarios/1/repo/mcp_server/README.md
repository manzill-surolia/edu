# mcp_server · Four tools, and errors that say what to do next

| File | What it does |
| --- | --- |
| `server.py` | Checks each call, runs it, names the kind of failure. `--serve` starts it as a real MCP server, behind the refund guard |
| `schemas.py` | The descriptions Claude chooses by, and the strict schemas |
| `errors.py` | `ok()` and `fail(category, retryable, message)` |

| errorCategory | isRetryable | Example | Next move |
| --- | --- | --- | --- |
| transient | true | The order system timed out | Send the same call once more |
| validation | false | Order id `1001` | Correct the call, or ask the customer |
| business | false | Refund above the order total, before delivery, or more than 30 days after it | Explain the rule |
| permission | false | Someone else's order | Stop, share nothing |

**Remember:** an empty search result is an answer, not an error.
