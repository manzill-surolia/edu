# tests · One file per exam page, and one for the whole pipeline

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_pipeline.py` | All five | Every part of the question lands in the right section, and no failure is hidden |
| `test_delegate.py` | E4.1 | A subagent sees only its brief; no synthesis without the findings |
| `test_parallel.py` | E4.2 | Two calls of one response really overlap; their results go back in one message |
| `test_attribution.py` | E4.3 | A made-up excerpt, a lost source or date, and a percentage under the wrong source are caught |
| `test_errors.py` | E4.4 | A timeout reaches the coordinator with its query and partial results; a refusal is not marked retryable; a retry that works closes the gap |
| `test_conflicts.py` | E4.5 | Dropping, averaging, splitting or hiding one of two figures is caught |

```bash
python -m unittest
```
