# errors · A failed subagent says what it tried and what it found

| File | Exam page | What it does |
| --- | --- | --- |
| `coverage.py` | E4.4 | Runs the team, goes on after a failure, and checks that the report names every failed subagent and only real sources |
| `deadline.py` | E4.4 | Stops a subagent at its deadline and keeps the results it already had |
| `context.py` | E4.4 | The structure every coordinator in this project receives instead of a report, with whether a retry is worth it |

| What happened | What the coordinator gets | What it can do |
| --- | --- | --- |
| A wrong file name | Nothing: the subagent reads the error and corrects itself | |
| The search found nothing | A normal report that says so | Write that no source was found |
| The search timed out | `failure_type`, `is_retryable`, `attempted_query`, `partial_results`, `alternatives`, `detail` | Retry narrower, or report the gap |
| Claude ran out of tokens or rounds, or its reply is not JSON | The same structure with that type, the brief and `is_retryable: true` | The same |
| Claude refused | The same structure with `is_retryable: false` | Report the gap: the same brief would most likely be refused again |

**Remember:** an empty result means "looked, found nothing". A timeout means "nobody knows yet".
