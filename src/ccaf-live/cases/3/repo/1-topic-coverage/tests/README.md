# tests · The rule this project holds

| Tests in `test_topic_coverage.py` | Exam page | The rule they hold |
| --- | --- | --- |
| `MapTest` (5) | C3.1 | A map with a skipped angle, a shared subject or a dropped domain is not accepted; six narrow subtasks don't help |
| `StartTest` (4) | C3.1 | Without a map nobody starts; a forgotten domain holds back all calls; six subagents can work side by side |
| `CoverageTest` (5) | C3.1 | The same topic gives 2 domains before and 5 after; no gap looks like a covered domain |
| `FilesTest` (3) | C3.1 | The agent files and the code describe one team; no comment and no label reaches Claude |

```bash
python -m unittest
```

**Remember:** the test that matters most compares the two reports by label. Both teams did their job; only one was asked about the whole topic.
