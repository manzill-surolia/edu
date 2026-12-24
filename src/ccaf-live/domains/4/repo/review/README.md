# review · Task 4.6: a review in passes, and what a person still checks

| File | Exam page | What it does |
| --- | --- | --- |
| `pass_desk.py` | D4.6 | The program. `review()` runs all passes over one pull request; then the same idea for the invoices |
| `instances.py` | D4.6 | The request of each instance: one file, all files, or the claims to judge |
| `across.md` | D4.6 | The rules of the pass across the files: three names for what takes two files to see |
| `check.md` | D4.6 | How the check judges a claim, and what its confidence means |
| `routing.py` | D4.6 | `route()` sends a finding by its level, or to a person; `join()` makes one comment for each line |
| `measure.py` | D4.6 | How often right, for each kind and field; the limits; which values a person reads; the alarm |
| `old_desk.py` | D4.6 | The review before: everything in one request, and the author who checks its own work |

```
PR-68, nine files
  each file alone --> 9 instances: what is wrong inside this file? --+
  all files --------> 1 instance: how do they work together? --------+
                                                                     v
  all files, and what was found --> 1 instance: is it true? How sure?
    not sure enough, or no verdict --> a person first
    sure, rejected ------------------> dropped, with the reason
    sure, confirmed -----------------> its level decides
                                         high: closes the merge
                                         medium, low: a comment
```

| Reviewer | What it is sent | What it doesn't get | Problems found |
| --- | --- | --- | --- |
| One pass | all files, all rules | | 3 of 7 |
| The author | the same, behind its own report | | 1 of 7 |
| A pass per file | one file, the rules of Task 4.1 | the other files | 5 of 7 |
| The pass across | all files, `across.md` | what the passes per file found, the author's report | the other 2 |
| The check | all files and the claims, `check.md` | how bad each one is, and the reasons for it | it only judges |

The counts come from the scripted replies. They show which request holds what. They are not a test of Claude. With `--live` one
pass may find all seven, because nine files of 6 to 26 lines are few. The more and the longer the files, the more a pass for
each of them is worth.

## Reviews

- **What is an instance?** The API keeps nothing between two requests. So a request with one message is a new instance: it can't
  know who wrote the code. Claude Code has this built in. `/code-review` reviews the diff in a fresh subagent that hasn't seen your
  conversation ([Best practices](https://code.claude.com/docs/en/best-practices)).
- **Why isn't "forget your reasons" enough?** The reasons are still in the conversation, and so is what the author has decided.
  Only a request without them is free of them. More thinking in the same session has the same reasons in view.
- **Why doesn't the pass across get the list of findings?** It would look at the same places again. Without the list it names some
  problems twice, and `join()` makes one comment of them.
- **Why does the check get the claims, then?** It isn't looking for anything. It has one question for each claim, and all files to
  answer it: `quick_pay.py` doesn't catch an error, but `window.py` does.
- **An empty list of comments says "nothing to say".** So the desk posts none while a pass is missing or a finding still waits for a
  person.
- **No tests in a review.** The tests of paydesk need a bank and a database. Run them in CI, where both are there. The passes read.
- **Not the same review three times.** If only findings count that two of three runs share, a problem that one run saw is lost.
- **When one pass is enough:** PR-61 to PR-67 have one file each. They go to `criteria/review_desk.py`.

## Confidence and samples

| Kind | How often right | What happens to it |
| --- | --- | --- |
| PDF | about 99% in every field | nobody checks a value from 0.60 on |
| mail | 90% to 98% | a limit for each field, from 0.70 to 0.90 |
| scan | 43% to 57% | no confidence is good enough: a person reads every value |

- **The average said 95%.** The scans are 60 of 1,000 invoices, so they hardly move it. By field alone they are hidden too.
- **A confidence is an estimate, not a share of right answers.** Of the scans that were 0.90 sure or more, about two thirds were
  right. So the limits come from values that people have read again (`backend/read_again.py`), one for each kind and field.
- **Confidence is not severity.** "Post from 0.85 on, else hide" hides two problems of level high here, because they were harder to
  prove. In this project a low confidence brings a person, never silence.
- **Measure again** after another prompt, model or kind of document. The limits were set and counted on the same values, so the
  next sample is the real test.
- **Samples:** every month a person reads 100 of the values that nobody had to check, of each kind and field. Pick them at random.
  One sample of everything would hold only a few mails.
- **After an alarm** the field stops being automatic first. Then look for the cause: new suppliers, a new form, another model,
  another program that reads the PDF. A higher limit doesn't help, because the wrong ones were sure. An example in the prompt
  (Task 4.2) helps when you know what it has to show.

All figures in `backend/read_again.py` are made up.

**Remember:** give each instance one question and only what it needs for it. And never let one average speak for all kinds.
