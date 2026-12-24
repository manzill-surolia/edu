# review · What Claude is asked, and what the code does with the answer

| File | Exam page | What it does |
| --- | --- | --- |
| `headless.py` | S5.1 | Builds the `claude -p` command, checks that the run finished, reads the findings |
| `criteria.py` | S5.2 | Measures the noise per category, and compares a vague prompt with an explicit one |
| `severity.py` | S5.3 | Rates the same snippets twice without `REVIEW.md` and twice with it, to see whether the levels stay put |
| `multi_pass.py` | S5.4 | A pass per file, a pass across files, then a fresh session that checks every finding |
| `rerun.py` | S5.5 | After the next push: what is fixed, what is new, no repeated comments |
| `suggest_tests.py` | S5.5 | Test ideas that the project doesn't have yet, with a check in code |
| `sources.py` | | The code under review as text, with line numbers |

```
headless.py   ask() and review_diff(): one run, checked before anyone reads it
   ^
   used by criteria, severity, multi_pass, rerun, suggest_tests and ci/
```

| Problem | What helps | What doesn't |
| --- | --- | --- |
| Too many false positives | Say what to report and what to skip | "Be conservative" |
| Severity jumps between runs | A code example per level, and the unclear cases | More adjectives |
| Bugs missed in a big change | A pass per file, then one across files | A larger context window |
| The reviewer defends its own work | A new session | "Check your work again" |
| The second pass looks where the first one did | Send it only the code, remove repeats afterwards | The first pass's findings in its prompt |
| Old comments posted again | Send the earlier findings | Matching by line number |

**Remember:** each `claude -p` run starts with no memory. What it should know, you send.
