# Case studies 5: Claude Code for Continuous Integration

Scenario 5's case studies, each as a project of its own that you can run. Every project starts from the problem the case study describes and fixes it in code.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, and unzip it. You get the folder `ccaf-live-case-studies5` with one folder per case study.
3. Open a terminal in a case study's folder, for example `ccaf-live-case-studies5/1-review-criteria` (Windows 11: right-click the folder and choose **Open in Terminal**). Each one has its own README with the same steps.
4. Optional, so the packages stay inside the project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
5. `pip install -r requirements.txt` installs the packages that project lists. The scripted runs need none.
6. Run the project with scripted replies (no key, no cost): the command is in the table below (leave out its `cd` when your terminal is in that folder already). Then its tests: `python -m unittest`.
7. With real Claude: in the project's folder copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, and add `--live` to the command. A project that starts the `claude` command also needs Claude Code ([setup](https://code.claude.com/docs/en/setup)); its README says so.

## Project structure

```text
ccaf-live-case-studies5/
├── 1-review-criteria/              Case study 1: a review that knows what to leave out
│   ├── .claude/
│   │   ├── schemas/
│   │   │   └── review-output.json  C5.1  the shape of a review
│   │   └── CLAUDE.md         C5.1  the review standards, with code for every rule
│   ├── .github/
│   │   └── workflows/
│   │       └── code-review.yml  C5.1  the CI job that runs claude -p
│   ├── evals/
│   │   └── compare.py        C5.1  the program: python -m evals.compare
│   ├── review/
│   │   ├── command.py        C5.1  the claude -p command, old and new
│   │   ├── findings.py       C5.1  did the review finish, and what did it find
│   │   └── standards.py      C5.1  the text that Claude gets, and what has no rule yet
│   ├── api/                        the code under review: a small Express API
│   ├── demo/                       a stand-in for the claude command
│   ├── tests/                      python -m unittest
│   ├── CONVENTIONS.md        C5.1  how the team writes its API
│   └── README.md                   set up, structure, how it works
├── 2-multi-pass-review/            Case study 2: a big pull request, reviewed file by file
│   ├── .claude/
│   │   └── schemas/
│   │       ├── integration-review.json  C5.2  an issue between two files
│   │       └── local-review.json  C5.2  an issue inside one file
│   ├── .github/
│   │   └── workflows/
│   │       └── review-multi-pass.yml  C5.2  two jobs review, a third one joins
│   ├── ci/
│   │   └── job.py            C5.2  what each job of the workflow runs
│   ├── evals/
│   │   └── score.py          C5.2  which request could see which bug
│   ├── review/
│   │   ├── command.py        C5.2  the claude -p command, and did it finish
│   │   ├── merge.py          C5.2  one comment from both passes, without repeats
│   │   ├── multi_pass.py     C5.2  the program: python -m review.multi_pass
│   │   └── prompts.py        C5.2  the old prompt, and one for each pass
│   ├── demo/                       a stand-in for the claude command
│   ├── stock/                      the code under review: 14 small Python files
│   ├── tests/                      python -m unittest
│   ├── CLAUDE.md             C5.2  what each pass may see, for whoever edits the code
│   └── README.md                   set up, structure, how it works
├── 3-prompt-sample/                Case study 3: try the prompt on 5 pull requests, then on 200
│   ├── .claude/
│   │   ├── skills/
│   │   │   └── generate-tests-ci/
│   │   │       └── SKILL.md  C5.3  /generate-tests-ci: the tests for one change
│   │   └── CLAUDE.md         C5.3  the test standards: the prompt that gets refined
│   ├── .github/
│   │   └── workflows/
│   │       ├── test-generation-batch.yml  C5.3  sends the batch, and collects it later
│   │       └── test-generation-refinement.yml  C5.3  tries the sample
│   ├── checks/
│   │   ├── generated.py      C5.3  what is wrong with a generated test
│   │   └── runner.py         C5.3  runs a test with the pull request and without it
│   ├── ci/
│   │   └── batch.py          C5.3  the commands: sample, submit, collect
│   ├── refine/
│   │   ├── loop.py           C5.3  the program: python -m refine.loop
│   │   ├── request.py        C5.3  one request, for the sample and for the batch
│   │   ├── sample.py         C5.3  which five, and are they good enough
│   │   └── standards.py      C5.3  the old text, and the new one section by section
│   ├── billing/                    the code that needs tests
│   ├── demo/                       a stand-in for Claude
│   ├── pull_requests/              200 pretend pull requests
│   ├── tests/                      python -m unittest
│   └── README.md                   set up, structure, how it works
├── 4-batch-recovery/               Case study 4: only the failures of a batch go out again
│   ├── .claude/                    Claude Code's settings for this project
│   ├── .github/
│   │   └── workflows/
│   │       └── test-generation-batch-recovery.yml  C5.4  send, wait, recover, put together
│   ├── ci/
│   │   └── job.py            C5.4  the commands: submit, wait, recover, collect
│   ├── recovery/
│   │   ├── batches.py        C5.4  the first batch, waiting, counting tokens
│   │   ├── causes.py         C5.4  why a request failed, and the fix for it
│   │   ├── chunks.py         C5.4  cuts a long file between its functions
│   │   ├── night.py          C5.4  all results, the next batch, what is done
│   │   ├── report.py         C5.4  what is done and what is open
│   │   ├── request.py        C5.4  one request, its custom_id, its answer
│   │   └── run.py            C5.4  the program: python -m recovery.run
│   ├── demo/                       a pretend Claude API
│   ├── pull_requests/              200 pretend pull requests
│   ├── tests/                      python -m unittest
│   ├── CLAUDE.md             C5.4  what may go out again, for whoever edits the code
│   └── README.md                   set up, structure, how it works
└── README.md                       this file
```

## The case studies

| Case study | The problem | The fix | Run |
| --- | --- | --- | --- |
| 1 · Preventing False Positives in Automated Code Review | The review reports 8-12 things per pull request that are no issues, and developers ignore it | Categories to report and patterns to leave out, each with code, and the team's conventions | `cd 1-review-criteria` then `python -m evals.compare` |
| 2 · Structuring Multi-Pass Reviews for Large PRs | One review of 14 files is detailed at the start, shallow in the middle, and judges the same code in two ways | One pass per file, one pass across the files, and a merge in code | `cd 2-multi-pass-review` then `python -m review.multi_pass` |
| 3 · Iterative Prompt Refinement in CI Pipeline | Generated tests ignore the team's fixtures, repeat existing tests and miss cases like time zones | Try the prompt on five pull requests and add the missing rules, then send the batch of 200 | `cd 3-prompt-sample` then `python -m refine.loop` |
| 4 · CI/CD Integration with Error Recovery | 20 of the batch's 200 requests failed, most of them because the file was too long | Find the cause of each failure, cut the long files into chunks, and send only the failures again | `cd 4-batch-recovery` then `python -m recovery.run` |

**Remember:** each folder is a complete project. Open its README first.
