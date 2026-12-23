# errors · A failed subagent says what it tried and what it found

| File | Exam page | What it does |
| --- | --- | --- |
| `coverage.py` | E4.4 | Runs the team, goes on after a failure, and checks that the report names every failed subagent and only real sources |
| `deadline.py` | E4.4 | Stops a subagent at its deadline and keeps the results it already had |
| `context.py` | E4.4 | The structure every coordinator in this project receives instead of a report |

| What happened | What the coordinator gets | What it can do |
| --- | --- | --- |
| A wrong file name | Nothing: the subagent reads the error and corrects itself | |
| The search found nothing | A normal report that says so | Write that no source was found |
| The search timed out | `failure_type`, `attempted_query`, `partial_results`, `alternatives` | Retry narrower, or report the gap |
| Claude refused or ran out of tokens | The same structure, with that reason and the brief | The same |

**Remember:** an empty result means "looked, found nothing". A timeout means "nobody knows yet".
