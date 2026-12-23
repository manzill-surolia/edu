# alice · Alice's home folder

| File | Real place | What it does |
| --- | --- | --- |
| `.claude/CLAUDE.md` | `~/.claude/CLAUDE.md` | Her preferences, in every project on her machine |
| `.claude.json` | `~/.claude.json` | Adds her `forecast` server to the project's servers |
| `tools/forecast_server.py` | `~/tools/forecast_server.py` | The server itself, an experiment |

The program is in `tools/`, outside any project. When the team wants it, it moves to `mcp_servers/` and its entry to `.mcp.json`.
