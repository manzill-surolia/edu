# tests · The rule this project holds

| Tests in `test_compact_context.py` | Exam page | The rule they hold |
| --- | --- | --- |
| `ContextTest` (4) | C3.4 | Before the fix pages are in the coordinator's context. After it there is no page, and no finding that isn't in a summary |
| `HandOverTest` (4) | C3.4 | A summary is never longer than 500 tokens, code counts, and "cut off" isn't "nothing there" |
| `SaveTest` (2) | C3.4 | Only a page that was read can be a source, and broken input gets an answer |
| `ManifestTest` (6) | C3.4 | No search twice, a new coordinator goes on, and lost work is done again |
| `ReportTest` (4) | C3.4 | Synthesis reads the files, and only those of the session. The coordinator's context doesn't grow |
| `AgentToolTest` (1) | C3.4 | The coordinator can start the two kinds of research subagents, and nothing else |

```bash
python -m unittest
```

**Remember:** the first two tests play the same research. Look at what the last request to the coordinator holds.
