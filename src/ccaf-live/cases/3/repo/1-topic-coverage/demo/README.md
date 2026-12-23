# demo · Scripted Claude, so the project runs without a key

| File | Used by |
| --- | --- |
| `scripted_claude.py` | `coordinator/research.py` and the tests |

| Part it plays | What it does |
| --- | --- |
| The coordinator before the fix | Splits the topic into the case study's three subtasks (`NARROW`), then writes a report |
| The coordinator after the fix | Hands in `NARROW` as its first map, then `COMPLETE`, then starts six subagents and writes a report |
| A subagent | Searches, opens what the search returned, reports the first sentence of each source |

The subagents work on what the tools really return, so their findings come from `backend/library.py`. With `--live`,
`claude_env.get_client()` ignores the script and returns the real client.

**Remember:** scripted replies prove what the code does with a narrow split. They don't say how often Claude makes one.
