# demo · Scripted Claude, so the project runs without a key

| File | Used by |
| --- | --- |
| `scripted_claude.py` | `coordinator/pipeline.py` and the tests |

| Replies | What happens in them |
| --- | --- |
| `BEFORE` | Three subagents read their sources and write summaries. Synthesis writes a report of four sentences |
| `AFTER` | The same three hand over findings, and synthesis merges them |

| Scripted mistake in `AFTER` | What finds it |
| --- | --- |
| web-search rewords an excerpt | `provenance/contract.py`: it is not a sentence of the source |
| web-search leaves a url empty | `provenance/contract.py`: it doesn't fit the schema |
| synthesis adds "Trials finish sooner and cost less" | `provenance/report.py`: no finding is behind it |
| synthesis forgets the study that disagrees | `provenance/report.py`: a finding is in no claim |

With `--live`, `claude_env.get_client()` ignores the replies and returns the real client.

**Remember:** scripted replies prove what the code does with a mistake. They don't say how often Claude makes one.
