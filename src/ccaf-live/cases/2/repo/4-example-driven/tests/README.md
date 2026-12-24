# tests · The rules this project holds

| File | The rules it holds |
| --- | --- |
| `test_run_code.py` | Only the exact result passes, tricks included. Code that can't be used is a failure with a reason, never a crash |
| `test_loop.py` | Three examples go into the request, the fourth case doesn't. A failing case goes back with input, expected and actual. A repair that breaks an older case is found. The loop has an end |
| `test_import_forms.py` | A repair for one case can pass all four and still be wrong: a real form shows it |

```bash
python -m unittest
```

**Remember:** a check that only sees good versions proves little. Most of these tests hand it a bad one.
