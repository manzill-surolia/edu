# 04-state · Where an agent keeps what it knows (topic 1.10)

| File | Topic |
| --- | --- |
| `session_memory.py` | 1.10 Structured task state saved outside the model and injected compactly into each new session; the memory tool request shape |

| | In-context (the conversation) | External (file, DB, vector store, memory tool) |
| --- | --- | --- |
| Lifetime | One session, until compaction | Across sessions |
| Cost | Tokens on every turn | A read when needed |
| Visible to the model | Always | Only when loaded |
| Best for | The current step's working set | Durable facts, decisions, progress |
