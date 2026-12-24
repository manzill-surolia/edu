# tests · What this project holds

| File | The rules it holds |
| --- | --- |
| `test_checks.py` | Twelve tests: a test counts when it fails without the change; a name proves nothing; own data is found under any name; code that reaches for more than billing doesn't run; good tests are possible for all 200 |
| `test_refine.py` | Thirteen tests: one of every area; the sample gets the batch's request; a rule taken out brings its problem back; what the standards say about fixtures, tests and results is true |
| `test_batch.py` | Seven tests: nothing is sent when the sample fails; every request has its own id; results are found and checked in any order; the prices |
| `helpers.py` | Shared by the three |

```bash
python -m unittest
```

It also runs the six tests in `billing/tests/`: 38 in all.

**Remember:** the standards are a prompt, and a prompt can be wrong like code. So its examples have tests too.
