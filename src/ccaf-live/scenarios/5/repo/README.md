# Scenario 5: Claude Code for Continuous Integration

A CI pipeline that uses Claude Code to review pull requests and suggest tests. The aim is feedback that developers can act on, with few false positives. The code under review is `shop/`, a small checkout library with real bugs in it.

| Folder | What it does | Exam page |
| --- | --- | --- |
| `.github/workflows/` | The GitHub Actions job: runs `claude -p` on every push, then the gate | S5.6 |
| `REVIEW.md` | The rules for code reviews: what to report, what to skip, how to set the severity | S5.3 |
| `review/` | The review itself: headless run, criteria, severity, several passes, re-runs, test ideas | S5.1 to S5.5 |
| `ci/` | The gate that passes or fails the build, and the nightly batch | S5.6 |
| `prompts/` | Every prompt as a file, so a change to one shows up in a diff | S5.1 to S5.5 |
| `schemas/` | The JSON schemas for `--json-schema` | S5.1 to S5.5 |
| `runner/` | The one place that starts the `claude` command, or reads a saved reply | S5.1 |
| `shop/` | The code under review, after the first and the second push, and its `CLAUDE.md` | |
| `evals/` | Past findings and snippets with the team's own labels | S5.2, S5.3 |
| `replays/` | Saved `claude` output, so everything runs without a key | |
| `tests/` | One test file per exam page: `python -m unittest` | |

```
push to a pull request
  -> .github/workflows/claude-review.yml
       git diff | claude -p + prompts/review_diff.md + schemas/findings.json
                            + shop/CLAUDE.md + REVIEW.md
         -> review.json -> ci/gate.py -> exit 0: pass
                                         exit 1: a high finding blocks the merge
                                         exit 2: the review did not finish, run it again
every night, from a scheduler you set up
  -> ci/nightly_batch.py -> Message Batches API -> test ideas in the morning
```

The workflow is the smallest useful pipeline: one review and one gate. The gate shows its findings as annotations on that run, so they don't pile up from push to push. Add the other parts when you need them: `review/multi_pass.py` when pull requests get big, and `review/rerun.py` when you post the findings as pull request comments, which stay after the next push. `review/suggest_tests.py` suggests tests for one file now, `ci/nightly_batch.py` for every file overnight.

**Remember:** Claude reports, code decides. And a review that did not finish is not a clean review.

## Run it

```bash
python -m review.headless
```

That uses the saved replies: no key, no cost, the same output every time. The other pages: `review.criteria`, `review.severity`, `review.multi_pass`, `review.rerun`, `ci.pipeline`.

## Run it with real Claude

These pages start the `claude` command, so they need Claude Code as well as a key.

1. Install [Claude Code](https://code.claude.com/docs/en/setup)
2. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`)
3. Open `.env` and paste your key after `ANTHROPIC_API_KEY=`
4. `python -m review.headless --live`

If you already use `claude` with a login, skip steps 2 and 3. Your own user settings and `~/.claude/CLAUDE.md` apply to these runs too.

Only `ci/nightly_batch.py` calls the API directly. It needs `pip install -r requirements.txt` and a key, and sends a real, billed batch: `python -m ci.nightly_batch submit`.

## What reads which file

| File | Who reads it |
| --- | --- |
| `shop/CLAUDE.md` | Claude Code, in any run that starts in `shop/` or below: the shop's rules and testing standards. The workflow's `--bare` run skips every `CLAUDE.md`, so it passes this one in |
| `REVIEW.md` | Claude Code's own `/code-review` command reads it by itself, from the default branch. `claude -p` with a prompt of your own doesn't, so `review/` and the workflow pass it in |
| `.github/workflows/claude-review.yml` | GitHub, on every push to a pull request |

There is no `CLAUDE.md` at the top on purpose. It would reach every run, also the ones on pages S5.2 and S5.3 that compare a prompt with and without rules.
