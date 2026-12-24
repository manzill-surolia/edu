# ci · What the jobs of the workflow run

| File | Exam page | What it does |
| --- | --- | --- |
| `job.py` | C5.2 | One command per job: `local`, `integration`, `merge` |

| Job in `.github/workflows/review-multi-pass.yml` | Command | Result |
| --- | --- | --- |
| `local-analysis` | `python3 -m ci.job local pr.diff local-issues.json --live` | The issues of pass 1, and the files it could not review |
| `integration-analysis` | `python3 -m ci.job integration pr.diff integration-issues.json --live` | The same for pass 2 |
| `consolidate-results` | `python3 -m ci.job merge pr.diff local-issues.json integration-issues.json` | The comment; exit code 2 when something was not reviewed |

The jobs run on different machines. So each pass writes a JSON file, the workflow uploads it, and the last job downloads
both. A pass without `--live` stops with a message: scripted findings must never reach a real pull request.

**Remember:** a red check here means "the review is not complete". It says nothing about the code under review.
