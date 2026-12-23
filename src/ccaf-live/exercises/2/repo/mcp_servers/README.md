# mcp_servers · The server the whole team shares

| File | Exam page | What it does |
| --- | --- | --- |
| `tracker_server.py` | E2.4 | One tool, `get_ticket`. Refuses to work without `TRACKER_TOKEN` |
| `tickets.json` | E2.5 | The three tickets, also used by `workflow/plan_or_direct.py` |

| Where a server is written down | Scope | Who gets it |
| --- | --- | --- |
| `.mcp.json` in the project | project | Everyone who clones it, after approving it once |
| `~/.claude.json`, top level | user | You, in all your projects |
| `~/.claude.json`, under one project's path | local | You, in that project only |

Same name in two places: local wins over project, and project over user.

The team wrote this server because the tracker is its own. For a standard tool such as Jira or GitHub, use the server that already exists.

**Remember:** `.mcp.json` holds the name of the variable, each person's environment holds the token.
