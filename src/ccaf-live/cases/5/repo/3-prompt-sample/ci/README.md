# ci · The commands of the jobs

| File | Exam page | What it does |
| --- | --- | --- |
| `batch.py` | C5.3 | `sample`, `submit` and `collect`, and the price of both ways |

| Job | Command | What it does |
| --- | --- | --- |
| `sample` in `test-generation-refinement.yml` | `python -m ci.batch sample --live` | One round on the five. Red below 90% |
| `submit` in `test-generation-batch.yml` | `python -m ci.batch submit --live` | The same round, then the batch. Prints its id |
| `collect` in `test-generation-batch.yml` | `python -m ci.batch collect <id> --live` | Checks every result, saves the good files in `generated/` |

| Result of a request | What to do |
| --- | --- |
| `succeeded`, and the checks find nothing | Read the test and merge it |
| `succeeded`, but the checks find a problem | Write the missing rule first, then send it again |
| `succeeded`, but cut off (`max_tokens`) | Give it a higher `max_tokens` in `refine/request.py`, then send it again |
| `errored` | Read the message. The same request fails the same way again, unless it was an error of the server |
| `expired` | Send it again as it is. It never ran, and it cost nothing |

`python -m ci.batch submit 1041 1077 --live` sends only the pull requests that you name.

**Remember:** the gate and the batch get the same text in the same run, so nobody can change it in between.
