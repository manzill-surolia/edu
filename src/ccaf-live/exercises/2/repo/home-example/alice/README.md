# alice · Alice's home folder

| File | Real place | What it does |
| --- | --- | --- |
| `.claude/CLAUDE.md` | `~/.claude/CLAUDE.md` | Her preferences, in every project on her machine |
| `.claude/commands/diff-first.md` | `~/.claude/commands/diff-first.md` | Her own command `/diff-first`, in every project on her machine |
| `.claude.json` | `~/.claude.json` | Adds her `forecast` server to the project's servers |
| `tools/forecast_server.py` | `~/tools/forecast_server.py` | The server itself, an experiment |

In `.claude.json`, `${PYTHON:-python}` is her `PYTHON` variable, or else `python`, and `${HOME}` is her home folder, where the server's file is.

The program is in `tools/`, outside any project. When the team wants it, it moves to `mcp_servers/` and its entry to `.mcp.json`.
