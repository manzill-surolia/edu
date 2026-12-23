# home-example · What Priya has in her home folder

| File | Real place | What it does |
| --- | --- | --- |
| `.claude.json` | `~/.claude.json` | Adds her `data-model` server to the servers of every project she opens |
| `tools/data_model.py` | `~/tools/data_model.py` | The server, an experiment: which fields the tables of the claims system have, private ones too |

On a real computer these files are in your home folder, not in a project. They are here so that `servers/scopes.py` can show how they
go together with the team's `.mcp.json`. Your own file is never read. A real `~/.claude.json` has many more entries; change it with
`claude mcp add --scope user`.

`${HOME}` in `.claude.json` is her home folder, and `${LARKWAY_PYTHON:-python}` is her Python. When the team wants the server, the program
moves into the project and the entry into `.mcp.json`.

**Remember:** an experiment at home disturbs nobody. Git doesn't see it.
