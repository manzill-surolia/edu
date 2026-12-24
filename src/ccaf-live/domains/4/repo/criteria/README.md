# criteria · Task 4.1: what a review may report

| File | Exam page | What it does |
| --- | --- | --- |
| `review_desk.py` | D4.1 | The program. `review()` reviews one pull request by the rules, `review_all()` the whole queue; then both prompts are compared |
| `rules.md` | D4.1 | The rules, sent as the system prompt: what to report, what to leave out, three levels, each with an example |
| `request.py` | D4.1 | `for_claude()` reads the rules, `review_request()` builds one request, `read_findings()` reads the reply |
| `score.py` | D4.1 | Holds every finding against the decisions of the team, and counts what was missed |
| `old_desk.py` | D4.1 | The desk before: "be conservative", and a cut-off on confidence |

```
rules.md --> for_claude() --> system prompt --+
         \-> names under "Report" --> schema -+--> Claude --> read_findings()
pull request, with line numbers --> message --+                 |-- finished --> comments (backend/store.py)
                                                                |-- broke off -> a person reviews it
                                                                v
                                    backend/decisions.py --> score(): problem, no problem, missed
```

| Words that leave it open | What the rules say instead |
| --- | --- |
| "follow best practices" | Four names, each with a line to report and a line that is fine |
| "be conservative" | Three names to leave out, each with an example |
| "report any security risk" | A weakness is open now. Advice and a defence in place are left out |
| "how much it matters" | Is money or data hit? high. A result, or the program? medium. Only a log, a chart or a count? low |

What the desk tried before it had rules:

| The repair | What it does to the findings of the old prompt |
| --- | --- |
| Post only what has a high confidence | 8 of the 10 false positives stay, and 4 more problems are missed |
| Switch off the noisy categories | Fewer false positives today. The problem in `comments` is hidden with them, so it is for a short time only |

These counts come from the scripted replies and the 6 pull requests PR-61 to PR-66. They show how the code counts. The share
of the comments that are problems is called precision: 7 of 17 before, 8 of 9 after.

- **How to write a rule:** read a comment that was dismissed, give the reason a name, and add an example. Then run the
  comparison again: no problem may be missed because of the new name. Take the example from other code than the pull requests
  you compare on, or you only learn that Claude can copy.
- **Six pull requests are few, and the rules were written with them in view.** For a number you can trust, use changes that the
  rules' author hasn't seen, and more of them.
- **"Be conservative" can cost problems.** The docs say that Claude Opus 5 may take such words literally and report less
  ([Prompting Claude Opus 5](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5)).
- **The schema is no rule.** It makes sure that each finding has a line, a category and a level. It can't say if the finding
  is worth a comment.
- **Where the rules are kept:** the library page has them in `.claude/review-rules/`. Claude Code doesn't load a folder of that
  name by itself, so code has to read the file there too.

**Remember:** a reader must be able to answer each rule with yes or no. "Be careful" has no answer.
