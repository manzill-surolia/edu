# tests · What this project holds

| File | Exam page | The rules it holds |
| --- | --- | --- |
| `test_checks.py` | C5.3 | Twelve tests: a test counts when it fails without the change; a name proves nothing; own data is found under any name; code that reaches for more than billing doesn't run; good tests are possible for all 200 |
| `test_refine.py` | C5.3 | Thirteen tests: one of every area; the sample gets the batch's request; a rule taken out brings its problem back; what the standards say about fixtures, tests and results is true |
| `test_batch.py` | C5.3 | Seven tests: nothing is sent when the sample fails; every request has its own id; results are found and checked in any order; the prices |
| `helpers.py` | | Shared by the three |

```bash
python -m unittest
```

It also runs the six tests in `billing/tests/`: 38 in all.

**Remember:** the standards are a prompt, and a prompt can be wrong like code. So its examples have tests too.
