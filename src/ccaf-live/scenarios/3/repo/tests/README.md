# tests · One file per exam page, and one for `.claude/`

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_loop.py` | S3.1 | A subagent gets one message and nothing from the coordinator's conversation |
| `test_decompose.py` | S3.2 | A plan that misses an area starts nothing; a stopped subagent covers nothing |
| `test_scoped_tools.py` | S3.3 | Each role is sent only its own tools; verify_fact can't search, and "12" is not "412"; an answered question gets into the final draft |
| `test_provenance.py` | S3.4 | A changed quote is dropped; a draft that hides one side of a conflict is sent back |
| `test_errors.py` | S3.5 | A timeout is an error with details; an empty result is a normal answer |
| `test_pipeline.py` | S3.6 | A restart repeats no finished task; an unanswered search and both sides of a conflict reach the report; an unknown source is marked |
| `test_claude_code.py` | | `.claude/agents/` and `subagents/` describe the same team |

```bash
python -m unittest
```
