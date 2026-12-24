# ci · Task 3.6: Claude Code in a pipeline

| File | What it does |
| --- | --- |
| `pipeline.py` | The program. Pull request QB-271 goes through the pipeline, first with five mistakes, then without them |
| `claude_cli.py` | The two `claude -p` commands, with a line for CI after Claude Code's own system prompt, and `REVIEW.md` for the review. `Job`: a new machine for every job |
| `request.py` | What a run gets on stdin: the diff with line numbers, the earlier findings, the tests there are |
| `result.py` | What comes out: is it a result, which comments, is the check green |
| `old_jobs.py` | The same jobs before, each with one mistake |
| `findings-schema.json` | The form of a review: `earlier` (open or fixed) and `findings` (file, line, finding, fix, severity) |
| `tests-schema.json` | The form of new tests: code, why, name |

The two files that GitHub reads are `.github/workflows/claude-review.yml` and `.github/workflows/claude-tests.yml`. The two commands that
they run are `.claude/commands/review-pr.md` and `.claude/commands/missing-tests.md`. What a review reports and leaves out is in `REVIEW.md`
at the project's root. The pull request and the scripted Claude are in
`demo/`, the pretend GitHub is `backend/github.py`, and the model of `claude -p` is `claude_code/print_mode.py`.

```
pull request --> request.py --> claude -p "/review-pr" --> result.py --> comments on lines
     ^           the diff        CLAUDE.md, the rules      data or       exit code 0, 1 or 2
     |           + findings      Read, nothing else        no result
     +---------- of the last push <---------------------------- GitHub keeps the comments
```

## What each run has to get

| The run | It doesn't know | So the request says |
| --- | --- | --- |
| The review after the second push | what the first review found | each earlier finding, with an id. Claude answers: open or fixed |
| The run that writes tests | which cases have a test | each test with its calls and mocks, and the fixtures |
| The review of what Claude wrote | what the author thought | nothing. That is why it is another session |
| Every run | how the team works | nothing. `CLAUDE.md` and the rules load by themselves |

`.claude/rules/api-handlers.md` has two lines for a run that can't ask: which tests are worth it, and where the fixtures are.

## The command, word by word

| Part | What it does |
| --- | --- |
| `-p "/review-pr"` | One prompt without a person, then the end. A command from `.claude/commands/` works here too, and stdin becomes its `$ARGUMENTS` |
| `--output-format json` | Prints one JSON object: `subtype`, `is_error`, `result`, `session_id`, `total_cost_usd` and more |
| `--json-schema "$(cat ...)"` | Claude's data is in `structured_output`, checked. The flag takes the text of the schema. A file name is an error |
| `--append-system-prompt "This run is in CI ..."` | A line after Claude Code's own system prompt. Its rules for tools and safety stay |
| `--append-system-prompt-file REVIEW.md` | The review only: the team's rules for reviews, after Claude Code's prompt. The file comes before the line |
| `--tools "Read"` | The one tool it gets. A review needs no Bash, no Edit and no Write |
| `--permission-mode dontAsk` | What would need your yes is refused. Nobody is there to give it |
| `--max-turns 20 --max-budget-usd 1` | An end for a run that finds none |

A run can end with exit code 0 and without `structured_output`, when Claude writes a sentence and no data. `data_of()` in `result.py` looks
at all of it: `is_error`, `subtype`, and whether the data is there.

## Extend the system prompt, or replace it

| Flag | What the run's system prompt is | When it fits |
| --- | --- | --- |
| `--append-system-prompt "..."`, `--append-system-prompt-file F` | Claude Code's own, then your text | A run that does coding work: a review, new tests. Nothing is lost |
| `--system-prompt "..."`, `--system-prompt-file F` | Only your text | A job that is no coding agent, with its own name and rules. You write the rules for tools and safety yourself |

`CLAUDE.md` and the rules load with both: Claude Code puts them in the conversation, not in the system prompt. The two kinds can be
combined: `--system-prompt` with `--append-system-prompt`. `old_jobs.py` has a review that replaced the prompt.

## REVIEW.md: instructions for reviews only

`REVIEW.md` sits at the root. It says what a review reports, what it leaves out, and what each severity means. `CLAUDE.md` is for every
task, `REVIEW.md` for reviews alone.

| Who reads it | How |
| --- | --- |
| Code Review, the service on GitHub | By itself, from the base or the default branch, never from the pull request |
| `/code-review` in Claude Code | By itself, the root file from the default branch of `origin` (version 2.1.333 or later) |
| This pipeline's `/review-pr` | It is our own command, so `claude_cli.py` appends the file. The workflow takes it from main |

## Try it yourself

In a git repository with a branch, on Mac, Linux or in Git Bash:

```bash
git diff main...HEAD | claude -p "Which case has no test? One line each."
claude -p "/summarize-pr" --output-format json | python -c "import json, sys; print(json.load(sys.stdin)['result'])"
```

The review of this folder, with the same steps as on GitHub:

```bash
git diff main...HEAD > pr.diff
echo "[]" > comments.json
python -m ci.request review pr.diff comments.json > request.txt
claude -p "/review-pr" --output-format json --json-schema "$(cat ci/findings-schema.json)" \
  --append-system-prompt-file REVIEW.md --tools "Read" --permission-mode dontAsk --max-turns 20 --max-budget-usd 1 < request.txt > review.json
python -m ci.result comments review.json pr.diff comments.json
python -m ci.result gate review.json comments.json; echo "exit code $?"
```

The new tests for a file that has none:

```bash
python -m ci.request tests src/api/webhooks/stock.py src/api/webhooks/test_stock.py > request.txt
claude -p "/missing-tests" --output-format json --json-schema "$(cat ci/tests-schema.json)" \
  --tools "Read" --permission-mode dontAsk --max-turns 20 --max-budget-usd 1 < request.txt > tests.json
python -m ci.result tests tests.json src/api/webhooks/test_stock.py
```

Delete `pr.diff`, `request.txt` and the JSON files afterwards. On GitHub they are outside the repository, in `$RUNNER_TEMP`.

`python -m ci.pipeline --live` does eight such runs on a copy of this project in a temporary folder. It needs Claude Code on your computer, and
your key in `.env` or your login. Each run stops at 1 dollar. Your own `~/.claude/CLAUDE.md` is in these runs too. On GitHub's machine there is none.

## Claude Code today, in CI

Tried with version 2.1.358.

| Question | How it works today |
| --- | --- |
| Does a job without `-p` wait for a person? | It does when the job has a terminal. GitHub's machines have none. There, `claude` works as with `-p` even when you forget it. Write `-p` all the same: it is the documented way, on every machine |
| Does CLAUDE.md give the run its context? | Yes. But `--bare` leaves out CLAUDE.md, the rules, the commands and the hooks, and the docs say that it will become the default for `-p`. `/review-pr` is then only a word. That is why the workflows install one fixed version. `--append-system-prompt-file .claude/CLAUDE.md` brings one file back, without its `@` imports |
| Is the review a session of its own? | A separate job makes sure of it. On one machine, a `claude -p` without `--continue` and `--resume` is a new session too |

GitHub has an action, `anthropics/claude-code-action`, that installs and starts Claude Code for you. These workflows show the steps that it hides.

## Who can do what

- The step with the key has no GitHub token, and the steps with the token have no key. So text in a pull request can't make Claude post, push or
  merge something.
- A pull request can't change how it is reviewed. `.claude/`, `CLAUDE.md`, `docs/` and `ci/` come from the main branch, and the scripts of
  `ci/` run in `$RUNNER_TEMP`: in the folder with the pull request's files, `import json` would load a `json.py` that the pull request
  brings along. A `CLAUDE.md` below `src/` still comes from the branch, so look at such a change yourself.
- A pull request from a fork gets no secrets, so the job doesn't run for it.

## Limits

- Claude decides whether an earlier finding is fixed. When it says nothing about one, the finding stays open.
- An answer that somebody writes under a comment isn't in the request. A finding that the team accepts stays open, and a person merges.
- The list of earlier findings makes a second comment rare. It doesn't make it impossible.
- Claude Code puts the request into the context twice: as what was typed and in the command's text. A very big diff is better reviewed in parts.
- "Copies of one that exists" compares calls and mocks word for word. The same case with another number isn't counted.

The scripted Claude shows what each request holds. It is no measure of how good a review is.

**Remember:** `-p` makes a run end, a schema makes it readable, and the request holds what the last run knew. The review is a new session.
Append to Claude Code's prompt; replace it only for a job that is no coding agent.
