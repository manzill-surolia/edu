# demo · Scripted Claude, so the project runs without a key

| File | Used by |
| --- | --- |
| `scripted_reports.py` | `extraction/pipeline.py` and the tests |

| Name | What it holds |
| --- | --- |
| `FIRST` | The first record of each report. FR-101 and FR-102 have a misread figure, put in by hand |
| `AFTER_ERROR` | The record after the error feedback, for the three reports that get a retry |
| `ONE_TRY`, `WITH_RETRY` | The same replies in the order the two runs need them |

With `--live`, `claude_env.get_client()` ignores the replies and returns the real client.

**Remember:** scripted replies prove what the code sends and does. They say nothing about how often a retry helps.
