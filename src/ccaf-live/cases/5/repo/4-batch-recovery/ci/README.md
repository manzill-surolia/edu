# ci · The commands of the jobs

| File | Exam page | What it does |
| --- | --- | --- |
| `job.py` | C5.4 | `submit`, `wait`, `recover` and `collect`; hands the id of a batch to the next job |

| Job in the workflow | Command | What the next job needs from it |
| --- | --- | --- |
| `generate-tests-batch` | `python -m ci.job submit --live` | `batch_id` |
| `monitor-batch` | `python -m ci.job wait <id> --live` | that the batch has ended |
| `recover-from-failures` | `python -m ci.job recover <id> --live` | `retry_batch_id`, empty when there is nothing to send |
| `consolidate-results` | `wait`, then `python -m ci.job collect <id> <retry id> --live` | the files in `generated/`, the open list in `batch-metadata/night.json` |

These commands use your key, and `submit` sends all 200 requests. Most of them would work: Claude's real window holds even
the long files, so only the three pull requests that delete a file fail. For a small test use `python -m recovery.run --live`.

To repair what the retry batch left open, give both ids: `python -m ci.job recover <id> <retry id> --live`. With the
first id alone, the same failures would go out a second time.

**Remember:** hand on the ids, not the files. Every job runs on a new machine, and the API keeps the results for 29 days.
