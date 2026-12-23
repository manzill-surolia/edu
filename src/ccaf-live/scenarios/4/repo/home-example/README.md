# home-example · What Asha has in her home folder

| File | Exam page | What it does |
| --- | --- | --- |
| `.claude.json` | S4.3 | Asha's `~/.claude.json`: `memory` for all her projects, and her own `code-index` for this one |

On a real computer this file is in your home folder, not in the project. It is here so that `mcp_server/which_servers.py` can show how it combines with the team's `.mcp.json`. Your own file is never read.

**Remember:** personal and trial servers stay in `~/.claude.json`, where no teammate gets them.
