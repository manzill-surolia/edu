# evals · Is the new review better? Ask the labels

| File | Exam page | What it holds |
| --- | --- | --- |
| `compare.py` | C5.1 | The program: reviews every pull request with the old and the new set-up and counts |
| `history.json` | | 20 review comments of 30 days: `fixed`, or `dismissed` with the reason a person gave (`pattern`) |
| `pull_requests/` | | Six small diffs, one file each |
| `labels.json` | | What the team decided about the lines of those diffs: a `bug`, or no bug and `why` |

All of it is made up. In `history.json` 7 of the 20 comments are dismissed. That is the case study's 35%.

| Pull request | A real bug | Looks like one, but isn't |
| --- | --- | --- |
| `101-create-user` | none | No try/catch, no check of `req.body`, no login check: the case study's code |
| `102-order-list` | `req.query.status` inside the SQL text | An `ORDER BY` text from a fixed list |
| `103-import-users` | The call of 101 again, but in a nightly job, where nothing catches the error | The name `r` |
| `104-search-page` | `req.query.q` inside the HTML | Three commented-out lines |
| `105-ship-order` | An update without `await` | A query without try/catch |
| `106-price-format` | none | Short names, an unused import |

- **A finding is right** when its line and its category fit a label with a `bug`. The right line for the wrong reason
  doesn't count.
- **A finding without a label** is counted on its own. With real Claude it may be a bug that nobody saw, so a person looks
  at it and adds a label.
- **The six diffs are new to the standards.** The rules come from `history.json`. If a diff were in the rules too, the test
  would only show that Claude can find the same text again.

**Remember:** count the missed bugs next to the false positives. A review that never says anything has no false positives.
