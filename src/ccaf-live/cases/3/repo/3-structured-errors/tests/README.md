# tests · The rule this project holds

| Tests in `test_structured_errors.py` | Exam page | The rule they hold |
| --- | --- | --- |
| `SearchTest` (8) | C3.3 | Each failure has its type, keeps what arrived and names what is missing. Nothing published is no error |
| `HandOverTest` (6) | C3.3 | A subagent can't hide a failure, answer from memory, or lose a search when it is cut off |
| `RecoveryTest` (5) | C3.3 | No search that can't help, no endless tries, and broken input gets an answer |
| `ReportTest` (8) | C3.3 | Three results that looked the same are three different ones now. The gap stays, whatever synthesis writes |

```bash
python -m unittest
```

**Remember:** the test that matters most sends "All rules are covered." as the report's text. The gap still stands under it.
