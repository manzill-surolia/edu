# tests · What this project holds

| File | Exam page | The rule it holds |
| --- | --- | --- |
| `test_who_gets_it.py` | C2.1 | Before the fix only the lead has the standards, after it all eight people do, and the move lost none. A path rule follows its files into any folder, and a folder's file waits for work in its folder |

The second half of the file tries to break the fix in small projects of its own: a rule that git ignores, a typing mistake
in `paths`, a wrong field name, a copy left in a home folder, two files that import each other.

```bash
python -m unittest
```

**Remember:** the tests compare what each person has, not what the files say about themselves.
