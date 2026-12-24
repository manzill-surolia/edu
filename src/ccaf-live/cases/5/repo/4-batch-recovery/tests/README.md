# tests · The rules this project holds

| File | Exam page | The rules it holds |
| --- | --- | --- |
| `test_causes.py` | C5.4 | Six tests: one error type can have two causes; `succeeded` is not enough; more `max_tokens` is for a cut-off answer only; after three tries a person looks |
| `test_chunks.py` | C5.4 | Seven tests: every function is whole and in exactly one chunk; a cut after so many lines can break one; every chunk leaves room for the answer |
| `test_night.py` | C5.4 | Nine tests: only the failures go out again; results in any order find their pull request; two of three chunks are not a result; the tests of the chunks run |
| `test_job.py` | C5.4 | Six tests: a second recovery sends only what failed again; a batch that hasn't ended is not read; what is open is saved |
| `helpers.py` | | Shared by the four |

```bash
python -m unittest
```

**Remember:** test the recovery with a night that goes wrong. A night without failures proves nothing about it.
