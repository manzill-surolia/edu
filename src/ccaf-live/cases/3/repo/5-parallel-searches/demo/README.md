# demo · The request, and a stand-in for Claude

| File | Used by |
| --- | --- |
| `scripted_claude.py` | `coordinator/research.py` and the tests |

| Part it plays | What it does |
| --- | --- |
| The coordinator before the fix | One search in each reply, then synthesis, then `publish_report` |
| The coordinator after the fix | Tries both old habits first. Then: four searches, synthesis, a search for the EU, synthesis, `publish_report` |
| web-search | Searches in the words of its prompt and reports the first sentence of each source |
| synthesis | One statement for each search, and a gap for each region without a finding |

The subagents work on what the program really sent and what the tool really returned. The gap is not in the script: it is
there because `backend/library.py` returned no EU source. With `--live`, `claude_env.get_client()` ignores the script and
returns the real client.

**Remember:** scripted replies prove what the code does with a reply. They don't say how often Claude sends one search at a time.
