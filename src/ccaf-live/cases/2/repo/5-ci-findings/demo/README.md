# demo · A pull request, and what `claude` printed

| File | Used by |
| --- | --- |
| `pull_request_87.py` | `ci/review_pr.py` and the tests |

The folder `results/` holds one result for each way a run can end:

| File in `results/` | The run |
| --- | --- |
| `before.txt` | The old job, without a schema: prose |
| `review.json` | The review of pull request 87: 4 issues in 3 files |
| `no_issues.json` | A review that found nothing |
| `max_turns.json` | Stopped by `--max-turns` |
| `no_match.json` | No answer that fits the schema, after several tries |
| `sign_in.json` | Claude Code could not sign in |
| `prompt_only.json` | JSON asked for in the prompt, without `--json-schema` |

The files were written by hand in the shape that `claude -p --output-format json` prints, so their cost and time fields
are 0. With `--live` the program starts the real command and doesn't read them.

**Remember:** scripted results prove what the code does with them. They say nothing about how well Claude reviews.
