# shop · The code under review

A small checkout library, with one pull request that adds discount codes.

| Path | What it is |
| --- | --- |
| `CLAUDE.md` | The shop's rules and the testing standards. Every run that starts in this folder or below loads it |
| `first_push/` | The pull request: code, tests, and `change.diff`. It has real bugs |
| `posted_findings.json` | The review comments posted after the first push |
| `second_push/` | The code after the author's next push. Most bugs are fixed, and there is a new one |

## Try the suggested tests (from `review/suggest_tests.py`)

1. `pip install pytest`
2. Save the two kept tests from `replays/rerun/suggested_tests.json` as `first_push/tests/test_new.py`, with `from shop.cart import total` as the first line
3. In `first_push/`, run `python -m pytest`: 2 fail, because the code has two real bugs
4. Copy `first_push/tests` into `second_push/` and run it there: all 4 pass

**Remember:** a new test that fails is not always a bad test. It may have found a bug.
