# Case study 1: Preventing False Positives in Automated Code Review

A CI job lets Claude Code review every pull request. Its prompt said "bugs, errors, and potential issues", so it also reported things that are fine in this team's code, and developers stopped reading the comments. This project replaces the prompt with written standards: what to report, what to leave out, and code for each. Then it compares the old and the new review on six pull requests that people have labelled.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies5/1-review-criteria` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API), which the shared file `claude_env.py` can use. Neither the scripted run nor `--live` needs it here: `--live` starts the `claude` command instead.
5. Run it with scripted replies (no key, no cost, the same output every time): `python -m evals.compare`. The check of the standards alone: `python -m review.standards --check`.
6. Run the tests: `python -m unittest` (offline, no key).
7. For real Claude, install **Claude Code**: `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)). Check it with `claude --version`.
8. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m evals.compare --live`. It needs the key, because a `--bare` run doesn't use your Claude Code login. It makes 12 short reviews, and each one stops at about $0.50. `CLAUDE_MODEL` in `.env` picks the model. The CI job names its model in `.github/workflows/code-review.yml`: write the same one there, or the test that compares both commands fails.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
1-review-criteria/
├── .claude/
│   ├── schemas/
│   │   └── review-output.json        the shape of a review: a finding has one of 6 categories
│   ├── CLAUDE.md                     the review standards: report this, leave that out
│   └── settings.json                 Claude Code: the tests don't ask first; no Read of .env
├── .github/
│   └── workflows/
│       └── code-review.yml           the CI job: claude -p with the standards on every pull request
├── api/                              the code under review: the shop's staff API, on Express 5
│   ├── models/
│   │   └── user.js                   a model that checks its own input
│   ├── routes/
│   │   └── customers.js              a route as the team writes it, without try/catch
│   ├── app.js                        the staff check, the routes, the error middleware
│   ├── db.js                         sends values apart from the SQL text
│   ├── package.json                  Express 5, or the first convention would be false
│   └── README.md
├── demo/
│   ├── stand_in.py                   a stand-in for the claude command: ten remarks and their rules
│   └── README.md
├── evals/                            is the new review better?
│   ├── pull_requests/                six small diffs, 101 to 106
│   ├── compare.py                    the program: the old and the new review of every diff, counted
│   ├── history.json                  20 old review comments, fixed or dismissed
│   ├── labels.json                   what the team decided about the lines of the six diffs
│   └── README.md
├── review/                           what the CI job uses
│   ├── command.py                    builds the claude -p command and compares it with the CI job's
│   ├── findings.py                   did the review finish? then its findings
│   ├── standards.py                  the standards as Claude gets them, and what has no rule yet
│   └── README.md
├── tests/
│   ├── test_compare.py               eleven tests of the counting and of the rules at work
│   ├── test_standards.py             ten tests of the standards, the command and the conventions
│   └── README.md
├── .env.example                      copy to .env and paste your key (only for --live)
├── .gitignore                        keeps .env out of git
├── CONVENTIONS.md                    how this team writes its API: sent with the standards
├── claude_env.py                     reads .env and sets the model; the switch for --live
├── explain.py                        prints the # lines above each step, so a run explains itself
├── READING_PYTHON.md                 how to read the Python here
├── requirements.txt                  the one package that claude_env.py can use
└── README.md                         this file
```

## How it works

```
const user = await User.create(req.body);       the same call, without try/catch

vague:     "bugs, errors, and potential issues"
           in a route  -> "could crash the server"        FALSE POSITIVE
explicit:  "### express_middleware" with code, and CONVENTIONS.md
           in a route  -> left out: the error middleware catches it
           in a job    -> reported: nothing catches it there

.claude/CLAUDE.md + CONVENTIONS.md -> review/standards.py -> review/command.py -> claude -p
                                                          -> review/findings.py -> comments on the diff
```

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| 1. Analyze the false positives of 30 days | `dismissed()` in `review/standards.py`, from `evals/history.json` | 1 |
| 2. Take the criteria from the team's standards | `CONVENTIONS.md`, and `gaps()` in `review/standards.py` lists what has no rule | 3 |
| 3. Category definitions with code in `CLAUDE.md` | `.claude/CLAUDE.md` | 2 |
| 4. A JSON schema for the output | `.claude/schemas/review-output.json` | 4 |
| 5. Test on past pull requests | `evals/compare.py`, with `evals/labels.json` | 6, 7, 8 |
| The CI job, before and after | `.github/workflows/code-review.yml`, and `review/command.py` | 5 |

**Remember:** with "potential issue" Claude has to guess what your team wants to hear. Say what to report and what to leave out, with code for both.

## Write the next rule yourself

One finding is still wrong in the scripted run: an `ORDER BY` text that comes from a fixed list looks like SQL injection. No rule covers it, because nobody had dismissed it before. Add this in `.claude/CLAUDE.md` above `## Never report`, then run `python -m evals.compare` again:

````markdown
### sql_from_a_fixed_list

A variable in the SQL text whose value comes from a fixed list in the code. Leave it out.

```javascript
const order = SORTS.get(req.query.sort) ?? 'id'; // OK: the caller picks from the list, no text gets through
```
````

The finding is gone, and the real SQL injection in the same file is still reported. Check both every time: a rule that is too wide hides bugs.

## Where this project differs from the case study

- The case study starts `claude -p` in the repository, and Claude Code loads `.claude/CLAUDE.md` by itself. That works. This job adds `--bare`, which the docs recommend for scripts: it doesn't start the hooks and MCP servers of the repository. It skips `CLAUDE.md` too, so the job passes the text in with `--append-system-prompt`. The docs also say that `--bare` will become the default for `-p`. A job that counts on `CLAUDE.md` would then lose its standards without an error.
- The case study says that Express catches the errors of `async` handlers. That is true from Express 5 on, so `CONVENTIONS.md` names the version and a test reads it in `api/package.json`.
- The case study leaves out a pattern that three or more other files use. This review gets no tools, so it can't look into other files. `CONVENTIONS.md` says what is normal, and `git diff -U20` shows 20 lines around each change. If your reviews need to read files, change `--tools ""` to `--tools "Read"` in both commands, and keep `evals/labels.json` where Claude can't read it.
- The schema has one more category, `logic_error`: the case study's level HIGH is about logic errors, but its list has no category for them. The severity comes last, after the explanation.
- The case study shows only part of its job. This one also installs Claude Code, passes the key and fetches the base branch's commit: `actions/checkout` fetches a single commit by default, and a diff needs two.
- The old job printed plain text. To count both reviews in the same way, the comparison gives the old prompt the same schema. Only the prompt and the standards differ.
- `CLAUDE.md` is read in every Claude Code session here, not only in reviews. Rules for reviews alone can go in a `REVIEW.md`. Claude Code's own `/code-review` command reads that file, but `claude -p` with a prompt of your own doesn't.

## What the numbers mean

- The case study reports that 35% of the comments were false before and 3% after, on 10 past pull requests. This project can't confirm that: without `--live` the reviews are scripted, by the ten remarks in `demo/stand_in.py`.
- What the scripted run does show: which text reaches Claude, that a rule taken out brings its false positive back, and how to count. The six pull requests were chosen because they are hard to judge, so the old review looks worse here than on normal ones.
- With `--live` the counts can change from run to run. Six pull requests are too few for a percentage. Use your own past pull requests, and run each one several times.

## Open it in Claude Code

- `.claude/CLAUDE.md` loads at the start of every session, with `CONVENTIONS.md`. So Claude knows the same standards when it writes code here.
- After a change to the standards ask Claude to run `python -m review.standards --check` and `python -m evals.compare`.
- `.claude/settings.json` lets Claude Code run the tests and the scripted comparison without asking, and denies reading `.env`. Its `ask` rule makes a `--live` run ask you every time, because it costs money.
