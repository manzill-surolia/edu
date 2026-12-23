# tests · The two rules this project holds

| Tests in `test_parallel_searches.py` | Exam page | The rule they hold |
| --- | --- | --- |
| `SpawningTest` (6) | C3.5 | One search at a time is held back; four in one reply start; synthesis waits; a finished search isn't repeated |
| `ClockTest` (2) | C3.5 | The same four searches take 8:00 in turn and 2:30 together; with the real clock four subagents work at the same time |
| `CoverageTest` (11) | C3.5 | No report goes out with a gap nobody searched for, even if synthesis forgets to name it; a gap nobody can close is named |
| `LoopTest` (4) | C3.5 | A coordinator that stops publishes nothing; a report goes out once; the start of the conversation stays the same |

```bash
python -m unittest
```

**Remember:** `test_code_finds_a_gap_that_synthesis_forgot` matters most. A check that trusts the note is only as good as the note.
