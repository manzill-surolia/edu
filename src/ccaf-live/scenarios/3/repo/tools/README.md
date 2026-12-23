# tools · Few per role, and honest when they fail

| File | Exam page | What it does |
| --- | --- | --- |
| `scoped.py` | S3.3 | One tool list per role, and a refusal for a tool that isn't on it |
| `verify_fact.py` | S3.3 | Checks one value in one known source. It can't search |
| `errors.py` | S3.5 | Retries a timeout, accepts an empty result, describes a failure that stays |
| `search_web.py` | S3.5 | The web search: "nothing matched" and "no answer" look different |
| `read_document.py` | | Opens a city PDF by name |
| `schema.py` | | Helpers that write JSON schemas |
| `mcp_server.py` | | The same tools as an MCP server, for Claude Code |

| What happened | What the subagent gets | What the report says |
| --- | --- | --- |
| Pages matched | The pages | The finding, with its source |
| Nothing matched | `status: answered`, an empty list | "searched, nothing found" |
| No answer after 3 attempts | `is_error`: type, query, attempts, alternatives | "NOT REACHED" |

**Remember:** an empty list is an answer. A timeout is a missing answer.
