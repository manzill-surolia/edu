# Case study 3: Iterative Prompt Refinement in CI Pipeline

A CI job lets Claude write the missing tests for 200 pull requests of a billing program. The first prompt said "comprehensive" and "follow project conventions". The tests built their own data, repeated tests that were there, and left out what billing gets wrong: rounding, time zones, refunds. This project tries the prompt on five pull requests, lets code check the tests, adds the missing rule, and tries again. Only a prompt that passes goes into the batch of 200.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies5/3-prompt-sample` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API and its batches). The scripted run doesn't need it.
5. Run it with scripted replies (no key, no cost, the same output every time): `python -m refine.loop`.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m refine.loop --live`. It sends 5 to 25 requests, runs Claude's tests on your computer, and builds the batch without sending it. `CLAUDE_MODEL` in `.env` picks the model.
8. Optional, to open the project in Claude Code and use its skill: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then run `claude` in this folder. The last part of this file says how to try the skill.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
3-prompt-sample/
├── .claude/
│   ├── skills/
│   │   └── generate-tests-ci/
│   │       └── SKILL.md              /generate-tests-ci: the tests for one change
│   ├── CLAUDE.md                     the test standards: the prompt that gets refined
│   └── settings.json                 Claude Code: the tests don't ask first; no Read of .env
├── .github/
│   └── workflows/
│       ├── test-generation-batch.yml             sends the batch, and collects it later
│       └── test-generation-refinement.yml        tries the sample when the standards change
├── billing/                          the code that needs tests, one function in a file
│   ├── tests/
│   │   ├── fixtures.py               create_user(), create_order(), create_invoice()
│   │   └── test_everyday.py          the six tests that are there already
│   ├── journal.py                    books an invoice
│   ├── login.py                      signs a user in
│   ├── payments.py                   takes a payment
│   ├── records.py                    User, Order, Invoice
│   ├── refunds.py                    gives a part of an invoice back
│   ├── reports.py                    the orders of one day
│   └── README.md
├── checks/                           is a generated test any good?
│   ├── generated.py                  the checks: own data, repeat, edge case, broken
│   ├── runner.py                     runs a test file with the pull request and without it
│   └── README.md
├── ci/
│   ├── batch.py                      the commands of the jobs: sample, submit, collect
│   └── README.md
├── demo/
│   ├── stand_in.py                   a stand-in for Claude that reads the prompt it gets
│   └── README.md
├── pull_requests/
│   ├── backlog.py                    200 pretend pull requests: five fixes for 40 clients
│   └── README.md
├── refine/                           the sample and the prompt
│   ├── loop.py                       the program: rounds on five, then the batch of 200
│   ├── request.py                    one request, the same for the sample and for the batch
│   ├── sample.py                     which five, one round on them, and the gate
│   ├── standards.py                  the old text, and .claude/CLAUDE.md section by section
│   └── README.md
├── tests/
│   ├── helpers.py                    shared by the tests
│   ├── test_batch.py                 seven tests: the gate, the ids, the results
│   ├── test_checks.py                twelve tests: what the checks find and what they let through
│   ├── test_refine.py                thirteen tests: the sample, the rounds, the standards
│   └── README.md
├── .env.example                      copy to .env and paste your key (only for --live)
├── .gitignore                        keeps .env and generated/ out of git
├── claude_env.py                     scripted replies or real Claude (--live); sets the model
├── explain.py                        prints the # lines above each step of a run
├── READING_PYTHON.md                 how to read the Python here
├── requirements.txt                  the one package for --live
└── README.md                         this file
```

## How it works

```
200 pull requests --> one of every area: 5 --> request --> Claude --> a test file
                                                  ^                       |
                                                  |                       v
                       .claude/CLAUDE.md: one more section  <-- no --  checks: good enough?
                                                                          |
                                                                         yes, 90%
                                                                          v
                                               the same request for all 200, as one batch
```

One pull request, three rounds. 1149 changes the daily report: an order now belongs to the day of the office (UTC-5), not to the day of the customer.

| Round | The order in the test | With the change | Without it | What the checks say |
| --- | --- | --- | --- | --- |
| 1, the old standards | `Order("O-9", ...)` at noon | Jan 15 | Jan 15 | own data, repeat, edge case |
| 2, "Time zones: ..." in words | `create_order("2025-01-15T12:00:00-05:00")` | Jan 15 | Jan 15 | edge case: the test has the right name, and finds nothing |
| 3, with an example | `create_order("2025-01-14T23:30:00-08:00")` | Jan 15 | Jan 14 | good |

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| 1. Look at the tests that failed | `problems()` in `checks/generated.py`, `by_kind()` in `refine/sample.py` | 3 |
| 2. Find the patterns of the domain | `## Edge cases` in `.claude/CLAUDE.md` | – |
| 3. Explicit standards, before and after | `BEFORE` in `refine/standards.py`, `.claude/CLAUDE.md` | – |
| 4. A workflow that tries five pull requests | `pick()` in `refine/sample.py`, `.github/workflows/test-generation-refinement.yml` | 1 |
| 5. Run it on the sample and read the output | `try_sample()` in `refine/sample.py` | 2 |
| 6. Change the prompt twice | `refine()` in `refine/loop.py`, `RULES` in `refine/standards.py` | 4, 5 |
| 7. The batch, once 90% of the sample pass | `enough()` in `refine/sample.py`, `submit()` in `ci/batch.py`, `.github/workflows/test-generation-batch.yml` | 6, 7, 8 |
| The skill | `.claude/skills/generate-tests-ci/SKILL.md` | – |

**Remember:** a gap in the prompt is in every answer. Find it with five requests, not with 200.

## Take a rule out

Delete the two entries in `.claude/CLAUDE.md` that begin with `- Time zones`, then run `python -m refine.loop` again. Pull request 1149 has no good test now, the run ends with `4 of 5 passed, 90% needed: no batch`, and nothing is built. Put them back afterwards.

For your own repository, change `backlog()` in `pull_requests/backlog.py`: `gh pr list` and `gh pr diff` give you the pull requests, `git show <commit>^:<file>` the code before one. Then write your own sections. The five in the sample show you which.

## Where this project differs from the case study

- The case study tries the sample with `claude -p` and sends the batch to the API. Those are two different prompts: Claude Code loads `CLAUDE.md`, has tools and can open files, a batch request can't. Here one function builds both requests, so the sample tests what the batch sends.
- The case study takes the last five merges from `git log`. Here it is one pull request of every area, because the last ones are often of one kind.
- The case study asks Claude for a list `edge_cases_covered` and counts that. A test can have "time zone" in its name and prove nothing, so here code runs every test with the change and without it.
- The case study's batch job waits 24 hours for the result. A job on GitHub's own machines ends after 6 hours, so here one run sends the batch and another one collects it.
- The case study's batch job starts for every new pull request, with one request in the batch. That would let the author wait up to 24 hours. A batch is for the 200 that nobody waits for. For one change, use the skill.
- The case study lets the CI job commit the new `CLAUDE.md`. Here the job changes nothing: a person writes the rule, and it goes through a review.
- The case study's example says that a refund of 0.33 on 99.99 is 33.33. It is 33.00. A wrong example teaches Claude the wrong thing, so `tests/test_refine.py` runs the examples of `.claude/CLAUDE.md`.
- The case study sends two payments at the same moment. The test here sends the second one after the first. That finds a missing check, not a race between two servers. For a race you need a test with your real database.
- The skill gets `git diff` and `python -m unittest` in `allowed-tools`, not all of `Bash`. And it doesn't ask when something is unclear, because nobody can answer in a CI job.
- The case study is in TypeScript with Jest. Here it is Python with `unittest`, so the tests can run in the browser too.

## What the numbers mean

- The case study reports good tests for 72% before and 94% after. This project can't confirm that: without `--live` the tests come from `demo/stand_in.py`, which we wrote to act out the problem. What the run does show is what each check finds, which section answers it, and that nothing is sent before the gate.
- `230` and `480` are counted from the rounds of this scripted run, in the price of one batch request. They assume that all requests are about the same size. With your own prompt the numbers are others, but the sample stays small: 15 direct requests cost as much as 30 in a batch.
- Five pull requests show the big gaps, not the rare ones. So `ci/batch.py` checks each result of the batch too, and only what failed goes out again: `python -m ci.batch submit 1041 1077 --live`.
- The standards are the same in all 200 requests. [Prompt caching](https://platform.claude.com/docs/en/build-with-claude/batch-processing#using-prompt-caching-with-message-batches) can make that part cheaper, also in a batch.
- The checks run code that Claude wrote. `unsafe()` in `checks/runner.py` refuses a file that imports or opens anything else, and your key is out of the environment before the first test runs. That is not a sandbox. If strangers can open pull requests, run the checks in a container.

## Open it in Claude Code

- `.claude/CLAUDE.md` loads at the start of every session, so Claude knows the test standards when it writes a test here.
- `/generate-tests-ci billing/refunds.py` writes the tests for a change you made in that file. It reads the change with `git diff`, and the folder you unzipped is no git repository yet: type `git init`, `git add .` and `git commit -m start` once.
- To try it, change the last line of `billing/refunds.py` to `return round(invoice.amount * Decimal(share), 2)`, then type the command. Afterwards type `git restore billing` and delete the new test file: the 200 pretend pull requests are made from the files in `billing/`.
- In a CI job the command is `claude -p "/generate-tests-ci billing/refunds.py"`, without `--bare`, because a bare run finds no skills.
- `.claude/settings.json` lets Claude Code run the tests and the scripted program without asking, and denies reading `.env`. Its `ask` rule makes a `--live` run ask you every time, because it costs money.
