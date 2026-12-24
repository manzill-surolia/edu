# demo · A pretend Claude API, so the project runs without a key

| File | Used by |
| --- | --- |
| `pretend_api.py` | `routing/day.py` and the tests |

| What | How the stand-in does it |
| --- | --- |
| The clock | Starts on a Monday at 07:00. It moves only when somebody waits, so a batch takes no real time |
| An answer | The values of `claims/labels.json`, but only those that are in the text the code really sent |
| Too long | More than 5,000 characters are refused. The real limit is the context window of the model |
| An image type Claude doesn't read | Refused, as by the real API |
| `FAULTS` | One request expires, and one answer is only text. Each happens once |
| The time a batch takes | 50 minutes. This is made up |

With `--live`, `claude_env.get_client()` returns the real client, and nothing here is used.

**Remember:** the stand-in shows what the code does with each result. It can't show how often a real request fails.
