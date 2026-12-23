# subagents · One job each, and only the tools for it

| File | Exam page | Name in the Agent tool | Tools |
| --- | --- | --- | --- |
| `web_search.py` | E4.1 | `web-search` | `search_web` |
| `document_analysis.py` | E4.1 | `document-analyst` | `read_document` |
| `synthesis.py` | E4.1 | `synthesis` | None |

| File | Exam page | What it does |
| --- | --- | --- |
| `runner.py` | E4.1 | Runs one subagent on one brief, in a new conversation |
| `team.py` | | The table of names and definitions that the coordinator and the runner use |

```
gets:      its own system prompt + its tools + ONE message, the brief
not:       the coordinator's conversation, or another subagent's report
gives:     its final text, or an error
```

**Remember:** a subagent without a search tool can't search for what the brief forgot. That is on purpose.
