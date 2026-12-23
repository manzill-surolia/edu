# demo · Scripted Claude, so the project runs without a key

| File | Used by |
| --- | --- |
| `scripted_claude.py` | `coordinator/research.py` and the tests |

| Part it plays | What it does |
| --- | --- |
| The coordinator | Replies in a fixed order: `before()` and `after()` |
| A research subagent | Searches the domains it was given, and saves each sentence of the articles that it really got |
| Synthesis | Opens every file it is told about, and writes from what the files hold |

Two mistakes are scripted. In both runs the coordinator asks for error correction a second time. Before the fix it also tells
synthesis that two domains are open that are covered. With `--live`, `claude_env.get_client()` ignores the script and
returns the real client.

**Remember:** scripted replies prove what the code does with a mistake. They don't say how often Claude makes one.
