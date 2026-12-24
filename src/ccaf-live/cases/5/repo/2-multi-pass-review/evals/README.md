# evals · One pull request with eight known bugs

| File | Exam page | What it holds |
| --- | --- | --- |
| `score.py` | C5.2 | For every bug: could a request see it, and was it found? |
| `stock_tracking.diff` | | The pull request: 14 files, as `git diff -U20` prints them. It leads to the code in `stock/` |
| `labels.json` | | The eight bugs, each with its file and lines. The bugs between files have two places |

| Verdict | What it means |
| --- | --- |
| `can't see` | No request held all the files that the bug needs. No prompt helps |
| `missed` | A request held them, but no issue is about the bug |
| `found` | An issue points at a line of the bug, or names both of its files |

The labels are never sent. An issue that fits no label is not wrong because of that: with real Claude it may be a bug that
nobody has labelled yet, so read it. The match is a rough one, by file and line. It doesn't read the explanation.

**Remember:** "missed" and "can't see" look the same in a review. Only the request tells them apart.
