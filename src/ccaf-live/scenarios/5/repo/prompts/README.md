# prompts · Every prompt as a file

| File | Exam page | Used for |
| --- | --- | --- |
| `review_diff.md` | S5.1 | The review of a pull request, here and in the GitHub workflow |
| `criteria.md` | S5.2 | What to report and what to skip |
| `criteria_vague.md` | S5.2 | The old "be conservative" prompt, kept to compare with |
| `rate_snippets.md` | S5.3 | The rating task, without any help |
| `one_file.md`, `across_files.md`, `verify.md` | S5.4 | The two kinds of pass, and the independent check |
| `rerun.md` | S5.5 | The review after the next push |
| `suggest_tests.md` | S5.5 | Test ideas, for one file now or for every file in the nightly batch |

Each file starts with a `<!-- note for people -->`: who sends it, and what the code adds at the end (the findings so far, or the name of a file). `runner/claude_cli.py` removes the notes before a prompt goes to Claude, on your computer and in the workflow, and does the same for `REVIEW.md`. Claude Code's own `/code-review` reads `REVIEW.md` by itself, and its docs don't say that it drops the notes, so they stay short.

**Remember:** what holds for every review is in `REVIEW.md`, and what holds for every task in `shop/CLAUDE.md`. Not here.
