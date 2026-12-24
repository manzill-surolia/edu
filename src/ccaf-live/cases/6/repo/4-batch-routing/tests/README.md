# tests · What this project holds

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_paths.py` | C6.4 | Nine tests of the paths: a claim that somebody waits for is never in a batch, both APIs get the same request, the costs are those of the case study, and a second batch goes out only when 24 hours are left |
| `test_recovery.py` | C6.4 | Nineteen tests of the recovery: results are matched by `custom_id`, each cause gets its own answer, only failures go again, a claim is saved whole or not at all, and no line of a long document gets lost |

```bash
python -m unittest
```

**Remember:** the tests look at what was sent and saved. They can't test how long a real batch takes.
