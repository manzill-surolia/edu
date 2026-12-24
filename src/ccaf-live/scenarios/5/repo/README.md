# Scenario 5: Claude Code for Continuous Integration

A CI pipeline that uses Claude Code to review pull requests and suggest tests. The aim is feedback that developers can act on, with few false positives. The code under review is `shop/`, a small checkout library with real bugs in it.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` wherever this file says `python`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-example5` folder.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API), which only `ci/nightly_batch.py` uses. The pages need no package: without `--live` they read saved replies, and with it they start the `claude` command.
5. Run the first page, with saved replies (no key, no cost, the same output every time): `python -m review.headless`. The other pages: `python -m review.criteria`, `review.severity`, `review.multi_pass`, `review.rerun` (its test ideas also run alone: `review.suggest_tests`), `ci.pipeline`. The gate that CI runs works on a saved review too: `python -m ci.gate replays/gate/one_high.json` prints the annotation GitHub would show on the diff and exits with 1, because the finding is high.
6. Run the tests: `python -m unittest` (offline, no key; they never start `claude`).
7. For real Claude, install **Claude Code** ([setup](https://code.claude.com/docs/en/setup)) and check it with `claude --version`. Every page's `--live` starts the `claude` command, one to five times (`review.multi_pass --live` makes five runs). On Windows use the native install, not npm: the pages stop at npm's `claude.cmd`, because cmd.exe would cut a prompt at its first line break.
8. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m review.headless --live`: one real review of `shop/first_push/change.diff`, with at most 15 turns and about $2. If `claude` already works with your login, you can skip the `.env` file. `CLAUDE_MODEL` in `.env` sets the model; your own user settings and `~/.claude/CLAUDE.md` apply to these runs too.
9. Only `ci/nightly_batch.py` calls the Claude API directly, without Claude Code. It needs step 4 and a key, as in step 8, and sends a real, billed batch: `python -m ci.nightly_batch submit` prints the batch's id, and `python -m ci.nightly_batch collect <id>` reads the results once it has ended.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
ccaf-live-example5/
├── .github/
│   └── workflows/
│       └── claude-review.yml         the GitHub Actions job: claude -p on each push, then the gate
├── ci/                               what CI runs after the review, and the nightly job
│   ├── pipeline.py                   a dry run here: the workflow, the gate, sync or batch
│   ├── gate.py                       review.json -> exit 0 pass, 1 a high finding, 2 not finished
│   ├── nightly_batch.py              test ideas for every file, as one Message Batches request each
│   └── README.md
├── evals/                            labelled by the team, to measure the prompts
│   ├── past_findings.json            12 old review comments, each labelled real or noise
│   ├── severity_snippets.json        3 new snippets with the level the team chose
│   └── README.md
├── prompts/                          every prompt as a file; Claude never gets its note for people
│   ├── review_diff.md                the review of a pull request, here and in the workflow
│   ├── criteria.md                   the explicit prompt: what to report and what to skip
│   ├── criteria_vague.md             the old "be conservative" prompt, kept to compare with
│   ├── rate_snippets.md              the rating task alone: high, medium, low or none
│   ├── one_file.md                   the pass per file: only what this one file shows
│   ├── across_files.md               the pass across files: only what needs two files to see
│   ├── verify.md                     the independent check: try to disprove each claim
│   ├── rerun.md                      after the next push: what is fixed, and only new problems
│   ├── suggest_tests.md              test ideas for one file: only what no test checks yet
│   └── README.md
├── replays/                          saved claude -p output, so every page runs offline (21 files)
│   ├── criteria/                     the answers to the vague and to the explicit prompt (2 files)
│   ├── gate/                         a review that passes, one that blocks, and an outage (3 files)
│   ├── headless/                     one good review and four ways a run can fail (5 files)
│   ├── multi_pass/                   a pass per file, one across files, the check (5 files)
│   ├── rerun/                        the review after the second push, four test ideas (2 files)
│   ├── severity/                     two runs without REVIEW.md, two with it (4 files)
│   └── README.md
├── review/                           what Claude is asked, and what code does with the answer
│   ├── headless.py                   builds the claude -p command, checks that the run finished
│   ├── criteria.py                   noise per category, and a vague prompt against an explicit one
│   ├── severity.py                   rates the same snippets twice without REVIEW.md, twice with it
│   ├── multi_pass.py                 a pass per file, one across files, a new session checks them
│   ├── rerun.py                      after the next push: what is fixed, what is new, no repeats
│   ├── suggest_tests.py              test ideas the project lacks, checked in code first
│   ├── sources.py                    the code under review as text, with names and line numbers
│   └── README.md
├── runner/                           the one place that starts the claude command
│   ├── claude_cli.py                 starts claude -p, or reads a saved reply; loads the prompts
│   └── README.md
├── schemas/                          the JSON schemas for --json-schema, one per kind of answer
│   ├── findings.json                 a finding: file, line, symbol, category, severity, issue, fix
│   ├── reported.json                 the ids of the snippets reported, and why
│   ├── ratings.json                  a level for each snippet: high, medium, low or none
│   ├── verdicts.json                 confirmed or rejected, and how sure
│   ├── earlier.json                  fixed or still_open, for each earlier finding
│   ├── tests.json                    a test's name, what it covers, its code
│   └── README.md
├── shop/                             the code under review: a small checkout library with real bugs
│   ├── first_push/                   the pull request, which adds discount codes
│   │   ├── shop/
│   │   │   ├── cart.py               cart totals: with a code, the total turns negative
│   │   │   ├── discounts.py          discount codes: an unknown code raises KeyError, not 0
│   │   │   └── payments.py           charges the card: logs its number, a timeout counts as paid
│   │   ├── tests/
│   │   │   ├── conftest.py           the cart_items fixture: two mugs and a kettle, 5000 cents
│   │   │   └── test_cart.py          the shop's two tests, for pytest
│   │   ├── change.diff               what the pull request changes: the diff that Claude reviews
│   │   └── README.md
│   ├── second_push/                  the same code after the author's next push
│   │   ├── shop/
│   │   │   ├── cart.py               the discount math fixed
│   │   │   ├── discounts.py          an unknown code now gives 0
│   │   │   └── payments.py           a timeout raises PaymentUnknown; a new refund() sends dollars
│   │   └── README.md
│   ├── CLAUDE.md                     the shop's rules and testing standards: runs in shop/ load it
│   ├── posted_findings.json          the 3 review comments posted after the first push
│   └── README.md                     also how to try the suggested tests with pytest
├── tests/                            the tests of each program, and helpers.py (8 files)
├── .env.example                      copy to .env and paste your key (only for --live)
├── .gitignore                        keeps .env, .venv/ and __pycache__/ out of git
├── REVIEW.md                         rules for reviews: report, skip, a line of code per level
├── claude_env.py                     reads .env; the switch between saved replies and real Claude
├── explain.py                        prints the # lines above each step, so a run explains itself
├── READING_PYTHON.md                 how to read the Python here
├── requirements.txt                  anthropic, only for ci/nightly_batch.py
└── README.md                         this file
```

## How it works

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

## What reads which file

| File | Who reads it |
| --- | --- |
| `shop/CLAUDE.md` | Claude Code, in any run that starts in `shop/` or below: the shop's rules and testing standards. The workflow's `--bare` run skips every `CLAUDE.md`, so it passes this one in |
| `REVIEW.md` | Claude Code's own `/code-review` command reads it by itself, from the default branch. `claude -p` with a prompt of your own doesn't, so `review/` and the workflow pass it in |
| `.github/workflows/claude-review.yml` | GitHub, on every push to a pull request |

There is no `CLAUDE.md` at the top on purpose. It would reach every run, also the ones in `review/criteria.py` and `review/severity.py` that compare a prompt with and without rules.
