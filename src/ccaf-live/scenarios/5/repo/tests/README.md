# tests · At least one file per exam page

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_headless.py` | S5.1 | A run that failed is never read as "no findings"; the review can't change files, and it has limits |
| `test_criteria.py` | S5.2 | Noise is measured per category; notes in a prompt file don't reach Claude |
| `test_severity.py` | S5.3 | The reviews get the same `REVIEW.md` that is tested, on snippets that are not its examples |
| `test_multi_pass.py` | S5.4 | No pass gets the findings of another; only a sure verdict posts or drops a finding; the reviewer has a new session |
| `test_rerun.py` | S5.5 | The earlier findings are sent; a moved line is still a repeat; a bug that comes back is reported again |
| `test_suggest_tests.py` | S5.5 | The existing tests are sent; a copied or empty suggestion is rejected; the kept ones catch real bugs |
| `test_ci.py` | S5.6 | High blocks, an outage fails; work that nobody waits for is a batch, with one request per file |
| `helpers.py` | | Records what the application sends to Claude |

```bash
python -m unittest
```

They never start the `claude` command.
