# checks · Is a generated test any good?

| File | Exam page | What it does |
| --- | --- | --- |
| `generated.py` | C5.3 | `problems()`: what is wrong with a test file |
| `runner.py` | C5.3 | Runs the file with the pull request and without it, and refuses code that reaches for more than billing |

| Problem | How code finds it | Why it matters |
| --- | --- | --- |
| own data | The file uses `User`, `Order`, `Invoice` or a mock, or no fixture at all | A new field in a class breaks every such test |
| repeat | The test passes without the pull request too, and gets the same kinds of answers as an existing one | Twice the work to maintain, nothing new found |
| edge case | No test passes with the pull request and fails without it | The case that the change is about can break again, and nobody sees it |
| broken | It doesn't run, fails with the pull request, or compares nothing | It says nothing about the code |

```
the test file --> with the pull request:    passes --+
              --> without the pull request: fails  --+--> it has seen the change
```

What the checks let through: a test that finds nothing and isn't like an existing one, next to a good test in the same
file. A person still reads the files before they are merged.

**Remember:** don't ask Claude which cases its tests cover. Take the change out and see which test fails.
