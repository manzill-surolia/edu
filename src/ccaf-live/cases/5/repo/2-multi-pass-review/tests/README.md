# tests · What this project holds

| File | Exam page | The rules it holds |
| --- | --- | --- |
| `test_multi_pass.py` | C5.2 | Fifteen tests: pass 1 sends one file per request, pass 2 all of them; no request of pass 1 can show a bug between files; a pass that failed is named and ends with exit code 2; the job that writes has no key |
| `test_merge.py` | C5.2 | Ten tests: only real repeats are dropped, never a second bug on the same line or a broken contract; the same line with two verdicts is found; the text of an issue can't call anybody |
| `test_stock.py` | C5.2 | Four tests: every labelled bug is real, and the diff is the code in `stock/` |

```bash
python -m unittest
```

**Remember:** the tests read the text of the requests. What a pass could see is certain, what it says is not.
