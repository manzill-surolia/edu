# tests · What this project holds

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_dates.py` | C6.1 | Six tests of the date check: a guess is never kept, only an order printed beside the date decides, and the prompt's table and the code read every example the same way |
| `test_claims.py` | C6.1 | Ten tests of the schemas, the routes and the call: the flexible schema accepts every true record, a guess becomes null and `unclear`, a value that isn't in the form goes to a person |

```bash
python -m unittest
```

One test shows a known limit: `test_the_check_cannot_tell_which_date_on_the_form_it_is`. If Claude copies the incident date,
code sees a printed date with one reading and lets it through.

**Remember:** the replies in these tests are scripted, so the tests hold the code, not Claude.
