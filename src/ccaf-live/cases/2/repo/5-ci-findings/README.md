# Case study 5: CI/CD Integration with Structured Output

A team has Claude Code review every pull request in GitHub Actions. The job posted whatever Claude wrote as one long comment, and nobody could tell which line it meant or how serious it was. This project turns the review into data: `claude -p` with a JSON schema returns a file, a line and a severity for every issue, and a small script posts each one on its line. The code under review is `src/`, the booking app of a bike workshop, with real faults in it.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies2/5-ci-findings` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `jsonschema`, which compares a review with the schema; every run needs it. It also installs `anthropic` (the Claude API), which only the shared file `claude_env.py` names. This project starts the `claude` command instead.
5. Run it with scripted results (no key, no cost, the same output every time): `python -m ci.review_pr`.
6. Run the tests: `python -m unittest` (offline, no key; they never start `claude`).
7. For real Claude, install **Claude Code**: `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)). Check it with `claude --version`.
8. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m ci.review_pr --live`. It makes one real review of `pull_request/change.diff`, with at most 20 turns and about $2. The comments go to the pretend GitHub, so nothing is posted. If `claude` already works with your login, you can skip the `.env` file. `CLAUDE_MODEL` in `.env` picks the model.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
5-ci-findings/
├── .claude/
│   ├── schemas/
│   │   └── pr-review-schema.json        the shape of a review: file, line, severity ...
│   ├── CLAUDE.md                        standards, levels, what to report
│   └── settings.json                    Claude Code: tests run without a question
├── .github/
│   └── workflows/
│       └── pr-review.yml                the review job on GitHub
├── ci/                                  what the job does with the review
│   ├── review_pr.py                     the program: the whole job on your computer
│   ├── claude_cli.py                    the claude -p command, and what starts it
│   ├── read_result.py                   a finished review, or the reason why not
│   ├── diff_lines.py                    numbers the lines of the diff
│   ├── post_comments.py                 one comment per issue, and a summary
│   ├── github_api.py                    three GitHub calls, and a pretend GitHub
│   └── README.md
├── demo/
│   ├── results/                         7 files: what claude can print, written by hand
│   ├── pull_request_87.py               the pull request, and which result is for what
│   └── README.md
├── pull_request/
│   ├── change.diff                      pull request 87: the diff that Claude reviews
│   └── README.md
├── src/                                 the app after pull request 87, faults included
│   ├── api/
│   │   ├── auth.js                      sign-in and sign-out
│   │   └── bookings.js                  a customer's bookings: the list, cancelling
│   ├── lib/
│   │   ├── async-route.js               the wrapper that catches a route's errors
│   │   └── db.js                        the connection to the database
│   └── README.md
├── tests/
│   ├── helpers.py                       a review and a run with the values you name
│   ├── test_read_result.py              8 tests: a failed run is not a review
│   ├── test_diff_lines.py               5 tests: numbers, and lines outside the diff
│   ├── test_post_comments.py            13 tests: on the line, none lost, none twice
│   ├── test_workflow.py                 6 tests: workflow, schema and CLAUDE.md agree
│   └── README.md
├── .env.example                         copy to .env, paste your key (for --live)
├── .gitignore                           keeps .env and the job's files out of git
├── claude_env.py                        reads .env; scripted results or --live
├── explain.py                           prints the # lines above each step
├── READING_PYTHON.md                    how to read the Python here
├── requirements.txt                     jsonschema, and anthropic for claude_env.py
└── README.md                            this file
```

## How it works

```
before:  claude -p "Review this pull request" -> prose -> one comment on the pull request

after:   git diff -> ci/diff_lines.py -> the diff with line numbers
                                            |
   .claude/CLAUDE.md (loads by itself) --+  v
   pr-review-schema.json ----------------+-> claude -p --output-format json --json-schema ...
                                            |
                                            v
         ci/read_result.py: did the run finish, and is the review what the schema says?
            |-- no  --> exit code 2: the check turns red, nothing is posted
            |-- yes --> ci/post_comments.py: is the issue's line in the diff?
                           |-- yes --> a comment on that line, unless it is there already
                           |-- no  --> a line in the summary
```

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| 1. Define a JSON schema for review findings | `.claude/schemas/pr-review-schema.json`, used by `schema_errors()` in `ci/read_result.py` | 1 |
| 2. CI instructions in the project's CLAUDE.md | `.claude/CLAUDE.md`, "Reviewing a pull request in CI" | 2 |
| 3. The GitHub Actions workflow | `.github/workflows/pr-review.yml`. `ci/post_comments.py` posts the inline comments and the summary | 3, 4, 5, 6, 7 |
| 4. Test the workflow | `ci/review_pr.py` does the whole job on your computer; `tests/` checks its rules | – |

**Remember:** the schema fixes the shape of the answer. Whether the run finished and whether the line exists, your code has to check.

## When something goes wrong

| What happens | What the job does |
| --- | --- |
| The run stopped at a limit, or Claude Code could not sign in | Exit code 2 and the reason. An empty review here would look like clean code |
| Claude found nothing | A summary with "Issues: none". That is a real answer |
| The issue is in a line or a file that the diff doesn't show | It goes into the summary. GitHub answers 422 to an inline comment there |
| GitHub refuses a line all the same | The same: the summary |
| The job runs again after a push | An issue with the same file, line and category gets no second comment. The summary lists it as still open. Code compares them with the earlier findings, so it doesn't depend on Claude |
| Claude writes `APPROVED` next to a critical issue | The summary says `CHANGES_REQUESTED` |

An issue never blocks a merge here; the job comments and stays green. Only a review that didn't finish turns the check red.

## Where this project differs from the case study

- **Schema:** `issues` is required. In the case study a file may come without it, and its script then stops with an error at that file. The short, required field `severity` is the last one of an issue. The [API docs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs/troubleshooting) advise that: a list in a JSON answer can stop after its first entry when each entry ends with a long text.
- **CLAUDE.md:** the case study tells Claude there to write JSON only and shows an example. `--json-schema` does that job, so the file says what a schema can't: what each level means, what to report, and an example of an issue and of a pattern that is fine.
- **What Claude gets:** the case study passes the names of the changed files. Here Claude gets the diff, with the line number in front of every line, so it copies a number and doesn't count.
- **The workflow's outputs:** the case study writes the file names and the JSON to `$GITHUB_OUTPUT`. That file takes lines like `name=value`, so two file names already make the step fail. And a file name that `${{ }}` puts into a script is run as part of it. Here the steps pass files to each other.
- **The script:** the case study posts with `actions/github-script`. This is Python, so the tests and the page can run it. The two GitHub calls for posting are the same ones. The workflow also asks for `pull-requests: write`, without which GitHub answers 403.

## In your own repository

1. The first lines of `.github/workflows/pr-review.yml` say what to copy and which secret to add.
2. Developers stop reading comments that are wrong. When one kind of issue is often wrong, take it out of "What to report" first. Then add two short examples to `.claude/CLAUDE.md`, one that is an issue and one that isn't, and put it back. The example about `asyncRoute()` there is such a pair.
3. This workflow leaves out `--bare` on purpose: a bare run doesn't load CLAUDE.md. The [docs](https://code.claude.com/docs/en/headless) recommend `--bare` for scripts and say that it will be the default for `-p` later. Then add `--append-system-prompt-file .claude/CLAUDE.md` to the command. Without `--bare`, the hooks and MCP servers in the checkout run too, which is one more reason to let an owner review changes to `.claude/`.
4. You don't have to write the script yourself: Anthropic's [GitHub Action](https://code.claude.com/docs/en/github-actions) can post inline comments too. With your own script you decide what is posted and where.

## Open it in Claude Code

- `.claude/CLAUDE.md` loads at the start of every session, on your computer as in CI. So "review my changes" in a terminal follows the same levels.
- `.claude/settings.json` lets Claude Code run the tests and the offline program without asking, and denies reading `.env`. Its `ask` rule makes a `--live` run ask you every time, because it costs money.

## What the run proves

- It proves what the code does: which results are used, which comment goes to which line, and that nothing is posted twice.
- The scripted results were written by hand. With `--live`, Claude may find other issues, or give one of them another level. The three faults of the pull request are real: the SQL text, the missing 404 and the query in a loop.
