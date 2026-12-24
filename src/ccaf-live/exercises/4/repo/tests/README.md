# tests · One file per exam page, and one for the whole pipeline

| File | The rule it holds |
| --- | --- |
| `test_pipeline.py` | Every part of the question lands in the right section, and no failure is hidden |
| `test_delegate.py` | A subagent sees only its brief; no synthesis without the findings |
| `test_parallel.py` | Two calls of one response really overlap; their results go back in one message |
| `test_attribution.py` | A made-up excerpt, a lost source or date, and a percentage under the wrong source are caught |
| `test_errors.py` | A timeout reaches the coordinator with its query and partial results; a refusal is not marked retryable; a retry that works closes the gap |
| `test_conflicts.py` | Dropping, averaging, splitting or hiding one of two figures is caught |

```bash
python -m unittest
```
