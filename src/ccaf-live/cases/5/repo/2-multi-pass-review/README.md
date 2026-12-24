# Case study 2: Structuring Multi-Pass Reviews for Large PRs

A CI job reviews a pull request with 14 files in one request. The first files get detailed comments, the ones in the middle get shallow ones, and the same line is a bug in one file and fine in another. This project splits the review: one `claude -p` run for each file, one run for what goes wrong between the files, and a merge in code that writes a single comment.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies5/2-multi-pass-review` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API), which the shared file `claude_env.py` can use. Neither the scripted run nor `--live` needs it here: `--live` starts the `claude` command instead.
5. Run it with scripted replies (no key, no cost, the same output every time): `python -m review.multi_pass`.
6. Run the tests: `python -m unittest` (offline, no key).
7. For real Claude, install **Claude Code**: `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)). Check it with `claude --version`.
8. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m review.multi_pass --live`. It needs the key, because a `--bare` run doesn't use your Claude Code login. It makes 16 short runs, and each one stops at about $1. `CLAUDE_MODEL` in `.env` picks the model.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
2-multi-pass-review/
├── .claude/
│   ├── schemas/
│   │   ├── integration-review.json        an issue of pass 2: two places, from and to
│   │   └── local-review.json              an issue of pass 1: a file and a line
│   └── settings.json                      Claude Code: the tests don't ask first; no Read of .env
├── .github/
│   └── workflows/
│       └── review-multi-pass.yml          the CI workflow: two jobs review, a third one joins
├── ci/                                    what the jobs of the workflow run
│   ├── job.py                             one command per job: local, integration, merge
│   └── README.md
├── demo/
│   ├── stand_in.py                        a stand-in for the claude command: nine findings
│   └── README.md
├── evals/                                 one pull request with known bugs
│   ├── labels.json                        the eight bugs: six in one file, two between files
│   ├── score.py                           could a request see the bug, and was it found?
│   ├── stock_tracking.diff                the pull request, 14 files
│   └── README.md
├── review/                                the passes and the merge
│   ├── command.py                         the claude -p command, and the check that it finished
│   ├── diff.py                            cuts the diff into files and numbers the lines
│   ├── merge.py                           one comment from both passes, without repeats
│   ├── multi_pass.py                      the program: the old single pass, then pass 1 and pass 2
│   ├── prompts.py                         the three prompts
│   └── README.md
├── stock/                                 the code under review: 14 small files, bugs included
│   ├── adjustments.py                     corrections after a count
│   ├── alerts.py                          products that are running out
│   ├── audit.py                           who changed the stock
│   ├── barcodes.py                        checks a barcode
│   ├── counting.py                        a stocktake
│   ├── levels.py                          units on the shelf
│   ├── orders.py                          orders from the web shop
│   ├── receiving.py                       deliveries that arrive
│   ├── reports.py                         the stock list of the morning
│   ├── reservations.py                    units that belong to an order
│   ├── restock.py                         what to order
│   ├── returns.py                         products that come back
│   ├── suppliers.py                       signed delivery messages
│   ├── transfers.py                       units for another warehouse
│   └── README.md                          which bug is in which file
├── tests/
│   ├── test_merge.py                      ten tests of the merge and the comment
│   ├── test_multi_pass.py                 fifteen tests: requests, failed passes, workflow
│   ├── test_stock.py                      four tests: the bugs are real
│   └── README.md
├── .env.example                           copy to .env and paste your key (only for --live)
├── .gitignore                             keeps .env out of git
├── CLAUDE.md                              Claude Code reads it first: what each pass may see
├── claude_env.py                          reads .env and sets the model; the switch for --live
├── explain.py                             prints the # lines above each step of a run
├── READING_PYTHON.md                      how to read the Python here
├── requirements.txt                       the one package that claude_env.py can use
└── README.md                              this file
```

## How it works

```
before:  14 files --> one request, every question --> detailed, shallow, contradictory

after:   file 1   --> pass 1 --+
         file 2   --> pass 1 --+   what one file shows
         ...                   +--> merge in code --> one comment, each issue
         file 14  --> pass 1 --+                      tagged by its pass
         14 files --> pass 2 --+   only what needs two files to see
```

A bug that needs two files: `reserve()` in `stock/reservations.py` used to raise `OutOfStock` and now returns `False`. `place()` in `stock/orders.py` still waits for the error, so it confirms orders without stock. Each file looks right on its own.

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| 1. See that one pass over many files gets shallow | `one_pass()` in `review/multi_pass.py`, `disagreements()` in `review/merge.py` | 1, 2 |
| 2. Phase 1, local issues per file | `local_pass()` in `review/multi_pass.py`, `.claude/schemas/local-review.json` | 3, 4 |
| 2. Phase 2, cross-file impacts | `integration_pass()` in `review/multi_pass.py`, `.claude/schemas/integration-review.json` | 5 |
| 3. GitHub Actions jobs, and one comment from both passes | `.github/workflows/review-multi-pass.yml`, `ci/job.py`, `review/merge.py` | 6 |
| 4. Test on pull requests whose bugs you know | `evals/stock_tracking.diff`, `evals/labels.json`, `evals/score.py` | 7 |

**Remember:** one pass per file for depth, one pass across the files for what stands between them. Neither can do the other's work.

## Where this project differs from the case study

- The case study's phase 1 is one `claude -p` call with the whole diff, and it says to split it per file for very large pull requests. Here it is split from the start. One call with 14 files is what caused the problem.
- The case study gives phase 2 the issues of phase 1, so that it can refer to them. A reviewer who gets a list looks where the list points, so here pass 2 gets the code only. The merge does what the list was for: it drops repeats and names the local issues of the same files. So neither job waits for the other.
- An issue of phase 2 has `files_involved` in the case study, a list of two or more. Here it has two required places, `from` and `to`, each with a line.
- The case study's job puts the whole diff into the command. Linux refuses an argument of more than 128 KB, so the files go in on stdin here. Claude Code reads up to 10 MB from it.
- When one run fails, the case study's workflow stops and writes no comment. Here the other files are still reviewed, the comment names what was not, and then the last job fails.
- The case study adds a new comment on every push. Here a push replaces the text of the old one.

## What it costs, and where it stops

- One run per file costs more than one run for all. If a pull request has a hundred files, put a few small files that belong together in one request. Keep the groups small, or the old problem is back.
- Pass 2 sees only the files that the pull request changes. A caller that nobody touched isn't in the diff. To find those too, change `--tools ""` to `--tools "Read"` in `review/command.py`, raise `--max-turns`, and ask pass 2 to open the callers.
- Two runs can still judge the same line in two ways. That is why the merge compares the lines and lists the difference for a person.
- The merge knows a repeat by its line, its category and its text. When real Claude describes one bug in two ways, both stay in the comment: a repeat costs a minute, a lost bug costs more.
- The case study reports 40% of its pull requests with contradictions before and under 1% after, on its own past pull requests. This project can't confirm that: without `--live` the replies are scripted. What the run does show is which request held which file, and that no request of pass 1 held both files of a bug between files.

## Open it in Claude Code

- `CLAUDE.md` loads at the start of every session: what each pass may see, and that the bugs in `stock/` stay.
- `.claude/settings.json` lets Claude Code run the tests and the scripted program without asking, and denies reading `.env`. Its `ask` rule makes a `--live` run ask you every time, because it costs money.
