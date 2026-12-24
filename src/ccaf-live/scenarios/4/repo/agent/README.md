# agent · Four jobs, one loop

| File | What it does |
| --- | --- |
| `fix_bug.py` | Fixes a small bug: find, change, prove |
| `coding_tools.py` | Small versions of Claude Code's tools, and why each one refuses |
| `explore.py` | Finds every caller of a function, also under its other names |
| `legacy_session.py` | Plans tests for old code, over two sessions and two forks |
| `scratchpad.py` | The plan, the findings and the files read, in `NOTES.md` |
| `boilerplate.py` | Writes a new module, with hooks around every write |
| `loop.py` | The loop all of them share |
| `sdk_agent.py` | The same on the Claude Agent SDK, for `--live` of `mcp_server/which_servers.py` and `boilerplate.py` |
| `workspace.py`, `console.py` | A throwaway copy of the code; printing for a narrow terminal |

| You want to know or do | Tool |
| --- | --- |
| Which files contain this text? | Grep |
| Is there a file with this name? | Glob |
| What exactly does this file say? | Read |
| Change one piece of a file | Edit, with text that occurs once |
| Edit finds no unique text | Read, then Write the whole file back |
| Create a file, or replace all of it | Write |
| Does it work? | Bash |

**Remember:** when Edit finds two matches, the exam guide's fallback is Read + Write. In daily work, first send more of the lines around it. `replace_all` changes both matches.
