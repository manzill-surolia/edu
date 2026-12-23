# subagents · One subagent at work

| File | Exam page | What it does |
| --- | --- | --- |
| `runner.py` | C3.2 | Runs one subagent in a conversation of its own, and sends its work back when `check` finds a problem |
| `tools.py` | | `search_web`, `read_document` and `search_studies`: one tool per research subagent, on the pretend library |

```
system prompt (.claude/agents/) + the coordinator's prompt
        |
        v
use the tool -> hand over -> check -> accepted
                   ^            |
                   |            v
                   +--- what is wrong with it (at most twice)
```

A tool result carries the url, title and date next to the text. `runner.py` remembers every source a subagent read, and a finding
is accepted only for one of them. The agent files name Claude Code's own tools; in this program `TOOLS` gives each subagent a
pretend one instead.

**Remember:** the subagent that read the source is the only one that can correct a finding. Send it back there, not on.
