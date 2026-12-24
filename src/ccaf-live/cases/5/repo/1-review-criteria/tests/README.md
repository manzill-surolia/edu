# tests · The rules this project holds

| File | Exam page | The rules it holds |
| --- | --- | --- |
| `test_standards.py` | C5.1 | Ten tests: every category and every dismissed pattern has a rule with code; the conventions go along, and they are true in `api/`; the CI job runs the command that was compared |
| `test_compare.py` | C5.1 | Eleven tests: the same call is left out in a route and reported in a job; without its rule the false positive is back; missed bugs count; the labels are not sent; an unfinished review is not an empty one |

```bash
python -m unittest
```

**Remember:** one test takes a rule out and the false positive comes back. That proves the rule reaches the review.
