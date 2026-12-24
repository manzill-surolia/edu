# tests · What this project holds

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_figures.py` | C6.2 | Fifteen tests of the check: a wrong net income fits the schema and fails the sum, a figure that nobody printed is caught even when the sum holds, and a missing figure is never called fixable |
| `test_retry.py` | C6.2 | Thirteen tests of the loop: the second request holds the report, the failed record and the exact error; a missing figure is not retried; the same figures twice, the limit and Claude's own doubt go to a person |

```bash
python -m unittest
```

One test shows a known limit: `test_the_check_cannot_tell_which_period_it_is`. If Claude takes all three figures from the
year before, they are printed and they add up.

**Remember:** the tests read what the code sent and saved. They can't test whether real Claude corrects itself.
