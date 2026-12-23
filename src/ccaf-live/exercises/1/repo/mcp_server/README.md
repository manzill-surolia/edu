# mcp_server · Four tools, and errors that say what to do next

| File | Exam page | What it does |
| --- | --- | --- |
| `tools.py` | E1.1 | The descriptions Claude chooses by, and the input schemas |
| `errors.py` | E1.3 | Turns an exception into a category, isRetryable and a description. Caps the retries |
| `server.py` | E1.3 | Runs a call and always returns a result. `--serve` starts it as a real MCP server |

| The employee writes | Tool |
| --- | --- |
| "What is the status of EX-204?" | `get_expense`: one claim, the id is known |
| "What did I claim in November 2026?" | `search_expenses`: many claims, no id |

| errorCategory | isRetryable | Example | Next move |
| --- | --- | --- | --- |
| transient | true | The expense system timed out or is down | The same call again, at most 3 tries |
| validation | false | There is no claim EX-240, or a month isn't YYYY-MM | Correct the input |
| permission | false | A colleague's claim | Say so, reveal no details of it |
| business | false | No receipt, or over $500 | Explain the rule |

**Remember:** write each description so that it also says when the other tool is the right one.
