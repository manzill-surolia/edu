# review · What Claude is told, how it is started, what comes back

| File | Exam page | What it does |
| --- | --- | --- |
| `standards.py` | C5.1 | Counts the dismissed comments, makes the text that Claude gets from `.claude/CLAUDE.md` and `CONVENTIONS.md`, and lists what has no rule yet |
| `command.py` | C5.1 | Builds the `claude -p` command, the old and the new one, and compares it with the CI job's |
| `findings.py` | C5.1 | Did the review finish? Then its findings, as data or as comments on the diff |

```
.claude/CLAUDE.md + CONVENTIONS.md --> standards.py --+
.claude/schemas/review-output.json -------------------+--> command.py --> claude -p --> findings.py
the diff, on stdin -----------------------------------+
```

| Command | Who runs it | What it does |
| --- | --- | --- |
| `python -m review.standards` | The CI job | Prints the text that every review gets |
| `python -m review.standards --check` | The CI job, and you after a change | Lists the gaps; exit code 1 if there is one |
| `python -m review.findings review.json` | The CI job | One line per finding, which GitHub shows on the diff; exit code 2 if the review didn't finish |

**Remember:** an empty list means "nothing found". No list means "the review failed". Don't mix them up.
