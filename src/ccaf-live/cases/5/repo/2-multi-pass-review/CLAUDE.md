<!--
C5.2 · The project's memory for Claude Code: what each pass may see, and what may never get lost
What it is for: Claude Code reads this file at the start of every session in this folder, so a change to the review
keeps the split. The review itself doesn't read it: its runs start with --bare, which skips CLAUDE.md.
Parts: how to run, the rules of the two passes, the merge, the bugs that are there on purpose.
-->
# Multi-pass review

A review of large pull requests in CI: one `claude -p` run per changed file, one run across all files, then a merge in code.

- Run it with `python -m review.multi_pass` (scripted replies) and test it with `python -m unittest` before you finish a change.
- **Pass 1 sees one file per request**, always with the same prompt. Group files only when a pull request is too
  big for that, and keep the groups small.
- **Pass 2 sees all changed files and one question:** what goes wrong between them? Don't send it the issues of pass 1,
  and don't ask it for local bugs.
- A pass that failed is written down in `failed`. It never counts as "nothing found", and the merge ends with exit code 2.
- The merge drops an issue only when the same thing is reported already. When in doubt, keep both.
- A new field in `.claude/schemas/` needs a line in `comment()` in `review/merge.py`, or nobody sees it.
- **The bugs in `stock/` are there on purpose.** Don't fix them: `evals/labels.json` and the tests need them, and
  `evals/stock_tracking.diff` must stay the same code.
- Never read or print `.env`.
