# demo · Scripted Claude, so the project runs without a key

| File | Used by |
| --- | --- |
| `scripted_claude.py` | `coordinator/research.py` and the tests |

| Part it plays | What it does |
| --- | --- |
| A research subagent | Makes the search its task names, then repeats the documents that the program really sent |
| The coordinator | Five replies in a fixed order: start three subagents, decide three times, end |
| Synthesis | Puts the findings together that the program really sent |
| Synthesis before the fix | Writes that there are no rules |

One decision is wrong on purpose: the coordinator asks the register for inspections again, though the key has expired. Code
refuses it. With `--live`, `claude_env.get_client()` ignores the script and returns the real client.

**Remember:** scripted replies prove what the code does with an error. They don't say how well Claude decides.
