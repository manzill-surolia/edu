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

What each part of `.mcp.json` does (JSON can't hold comments):

| Part | What it does |
| --- | --- |
| `"type": "stdio"` | Claude Code starts a program on your machine and talks to it over stdin and stdout |
| `"command": "${PYTHON:-python}"` | Your `PYTHON` variable if it is set, or else `python` |
| `"args"`: `${CLAUDE_PROJECT_DIR:-.}/mcp_servers/tracker_server.py` | Claude Code sets `CLAUDE_PROJECT_DIR` only inside the server's own environment, not when it reads this file, so the default `.` is used. The path is relative: start `claude` in the project folder |
| `TRACKER_URL` | Has a default, the team's tracker |
| `TRACKER_TOKEN` | No default: each person sets it in their own environment, so no token is committed |

The team wrote this server because the tracker is its own. For a standard tool such as Jira or GitHub, use the server that already exists.

**Remember:** `.mcp.json` holds the name of the variable, each person's environment holds the token.
