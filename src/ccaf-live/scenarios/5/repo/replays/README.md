# replays · Saved `claude` output

Without `--live`, `runner/claude_cli.py` reads these files instead of starting `claude`.

| Folder | Used by | What it holds |
| --- | --- | --- |
| `headless/` | `review/headless.py` | One good review, and four ways a run can fail |
| `criteria/` | `review/criteria.py` | The answer to each of the two prompts |
| `severity/` | `review/severity.py` | Two runs without `REVIEW.md`, two with it |
| `multi_pass/` | `review/multi_pass.py` | A pass per file, one across files, and the independent check |
| `rerun/` | `review/rerun.py`, `review/suggest_tests.py` | The review after the second push, and four suggested tests |
| `gate/` | `ci/pipeline.py` | A review that passes, one that blocks, and an outage |

They were written by hand in the shape that `claude -p --output-format json` prints. No model ran, so cost, time and token counts are 0.

**Remember:** they prove what the code does with an answer. They say nothing about how well Claude reviews.
