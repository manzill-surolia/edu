# mcp_server · Depot's own MCP server, code-index

| File | Exam page | What it does |
| --- | --- | --- |
| `which_servers.py` | S4.3 | Shows which servers two developers get from `.mcp.json` and `~/.claude.json` |
| `server.py` | S4.3 | The MCP server: `find_callers` as a tool, `depot://modules` as a resource |
| `tool_descriptions.py` | S4.4 | Which tool gets picked with the vague and with the clear description |
| `descriptions.py` | S4.4 | The two descriptions, and the server's `instructions` |
| `code_index.py` | S4.4 | The answers themselves, read from the code's structure |

| Scope | Where it is written | Who gets it |
| --- | --- | --- |
| local | `~/.claude.json`, under this project's path | You, in this project |
| project | `.mcp.json` in the project's root, in git | Everyone who clones the project |
| user | `~/.claude.json`, at the top level | You, in every project |

When a name occurs twice, the higher row wins.

**Remember:** share the server in `.mcp.json`, never the secret: write `${GITHUB_PAT}`.
