# subagents · One subagent at work

| File | Exam page | What it does |
| --- | --- | --- |
| `runner.py` | C3.1 | Runs one subagent in a conversation of its own and checks its findings |
| `tools.py` | | `search_web` and `fetch_document`, on the library, and three helpers for tool schemas |

```
.claude/agents/search-compliance.md   the system prompt and the tools
        +
the coordinator's prompt              the topic, the domain, its scope
        |
        v
an empty conversation: search -> open sources -> findings, each with a source_id
```

The agent files name Claude Code's own tools, `WebSearch` and `WebFetch`. Here these two names lead to `search_web` and
`fetch_document`. A finding whose source was not opened is dropped, and a subagent that never searched has no result.

**Remember:** all three subagents succeeded before the fix. Success means "did its task", not "covered the topic".
