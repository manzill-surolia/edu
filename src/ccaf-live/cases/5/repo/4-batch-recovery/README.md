# Case study 4: CI/CD Integration with Error Recovery

Every night a CI job sends one batch to Claude: write the missing tests for 200 pull requests. In the morning 180 answers are there and 20 requests have failed, most of them because the file was too long. This project finds out why each one failed, cuts the long files into chunks, sends only the failures again, and puts the chunks back together. At the end it says which pull requests have their tests and which are still open.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies5/4-batch-recovery` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API and its batches). The scripted run doesn't need it.
5. Run it on the pretend API (no key, no cost, the same output every time): `python -m recovery.run`.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m recovery.run --live`. The first batch is still played, with 10 pull requests, because it has to fail. The retry batch is real: a handful of requests, the chunks of one long file and one more. Most batches end within an hour. Claude's tests go to `generated/`. `CLAUDE_MODEL` in `.env` picks the model.
8. Optional, to open the project in Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then run `claude` in this folder.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
4-batch-recovery/
├── .claude/
│   └── settings.json              Claude Code: the tests don't ask first; no Read of .env
├── .github/
│   └── workflows/
│       └── test-generation-batch-recovery.yml        four jobs: send, wait, recover, put together
├── ci/
│   ├── job.py                     the commands of the jobs: submit, wait, recover, collect
│   └── README.md
├── demo/
│   ├── pretend_api.py             a pretend Claude API, and which requests go wrong on it
│   └── README.md
├── pull_requests/
│   ├── backlog.py                 200 pretend pull requests: price lists for 40 countries
│   └── README.md
├── recovery/                      the recovery itself
│   ├── batches.py                 the first batch, waiting for its end, counting tokens
│   ├── causes.py                  why a request failed, and the fix for each cause
│   ├── chunks.py                  cuts a long file between its functions
│   ├── night.py                   all results of a night, the next batch, what is done
│   ├── report.py                  how many pull requests are done, and what is open
│   ├── request.py                 one request, its custom_id, the reading of its answer
│   ├── run.py                     the program: the wrong way, then the recovery
│   └── README.md
├── tests/
│   ├── helpers.py                 shared by the tests
│   ├── test_causes.py             six tests: the cause and the fix
│   ├── test_chunks.py             seven tests: nothing gets lost in a cut
│   ├── test_job.py                six tests: the commands of the jobs
│   ├── test_night.py              nine tests: only the failures, and all the chunks
│   └── README.md
├── .env.example                   copy to .env and paste your key (only for --live)
├── .gitignore                     keeps .env and the results of a night out of git
├── CLAUDE.md                      Claude Code reads it first: the rules of the recovery
├── claude_env.py                  scripted replies or real Claude (--live); sets the model
├── explain.py                     prints the # lines above each step of a run
├── READING_PYTHON.md              how to read the Python here
├── requirements.txt               the one package for --live
└── README.md                      this file
```

## How it works

```
200 requests --> batch --> 180 good answers ------------------------------+
                   |                                                      |
                   +--> 20 failed: why?                                   v
                          12 too long        -> 36 chunks --+          put them
                           5 server error    -> the same ---+-> retry -> together
                           3 invalid request -> a person       batch     by custom_id
```

One long file, from the failure to its tests: `pr-1064` is the freight list of France, 95 functions. The run shows it too, under `[5]`.

| | Request | What came back |
| --- | --- | --- |
| First batch | `pr-1064` | `errored`, `invalid_request_error`. The input has 4,496 tokens, the pretend window holds 4,000 |
| Retry batch | `pr-1064-chunk-1of3`, `-2of3`, `-3of3` | Three test files. Together they test all 95 functions |

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| Prepare and submit the batch | `first_batch()` in `recovery/batches.py` | 1 |
| Poll the batch status | `wait()` in `recovery/batches.py` | – |
| Analyze the results, group the failures by type | `judge()` in `recovery/causes.py` | 2, 3 |
| Chunk large files for the retry | `chunks()` in `recovery/chunks.py` | 5 |
| Submit the retry batch, with only the failed requests | `next_batch()` in `recovery/night.py`, `retry()` in `recovery/run.py` | 4, 6 |
| Store the metadata of both batches | `save()` in `ci/job.py`, which writes `night.json` | – |
| Merge the original and the retry results | `tests()` in `recovery/night.py`, `report()` in `recovery/report.py` | 7, 8 |
| The four jobs of the workflow | `.github/workflows/test-generation-batch-recovery.yml` | – |

**Remember:** find the failures by `custom_id`, fix the cause, and send only those again. A pull request in chunks is done when all its chunks are.

## Take the fix out

In `recovery/causes.py` change `TOO_LONG: CHUNKS` to `TOO_LONG: SAME` and run `python -m recovery.run` again. The retry batch sends the 12 long files as they were, and all 12 fail again: 184 pull requests have tests, not 195. Change it back afterwards.

## Where this project differs from the case study

- The case study looks for the error types `context_length_exceeded` and `invalid_input`. The Claude API has neither. An input over the window comes back as `invalid_request_error`, and so does a request with a mistake in it. The words of the message can change, so the code counts the tokens of the request (`count_tokens`, free) to tell the two apart.
- The case study reads the failures from the answer to `GET /v1/messages/batches/<id>`. That one has the status and the counts. The results have an address of their own, `results_url`; in the SDK it is `client.messages.batches.results(id)`.
- The case study's jobs share files in `/tmp`. Every job runs on a new machine, so those files are gone. Here the jobs hand on the ids of the batches, and the API keeps the results for 29 days.
- The case study cuts with `split -l`, after so many lines. That can go through the middle of a function. `chunks()` cuts between two functions, and every chunk gets the imports, constants and helpers.
- The case study counts five rate limits and tries one again with a pause. Here the five are errors of the server. A batch waits for its turn by itself, so there is no pause to write. A `rate_limit_error` in a result gets the same fix.
- When the retry fails too, the case study calls it unrecoverable. Here the cause decides: a server error, or an answer that was cut off, goes into the next batch. Only the rest needs a person, and after three tries that is everything.
- The case study puts the results together as soon as the retry batch is sent. Here the last job waits for its end first.
- The case study's `max_tokens` is 2048. Claude's thinking counts too, and the tests for a chunk are long, so here it is 16,000.

## What the numbers mean

- 180, 20, 12, 5, 3 and 195 are the numbers of the case study's own example. `demo/pretend_api.py` plays them. They show what the code does with such a night, not how often real requests fail.
- The pretend window has 4,000 tokens, so the files stay short enough to read. Most Claude models hold 1 million ([context windows](https://platform.claude.com/docs/en/build-with-claude/context-windows)), so only a very long file fails there. A shorter one gets through, and then its answer can be cut off at `max_tokens`. That is the second cause in `recovery/causes.py`.
- A chunk has to leave room for its answer. The tests are about as long as the code, so `in_chunks()` in `recovery/night.py` allows half of the window or half of `max_tokens`, whichever is less.
- A request that `errored` or `expired` costs nothing. An answer that was cut off does, and so does a good answer that you ask for a second time.

## For your own repository

- Write your own `backlog()` in `pull_requests/backlog.py`: `gh pr list` for the pull requests, `git show <commit>:<file>` for the code. Use the same commit in every job. The `custom_id` says "chunk 2 of 3", and only the same file gives the same chunk.
- Better than a recovery: count the tokens of every long file before the first batch, and send its chunks at once. `in_chunks()` does that already.
- Try the prompt on a few pull requests first, as in case study 3. A recovery repairs requests, not a weak prompt.
- `chunks()` reads Python. For another language, give it that language's parser.
- The tests that come back are code nobody has read. The workflow saves them and doesn't run them.

## Open it in Claude Code

- `CLAUDE.md` loads at the start of every session: how to run and test, and the rules of the recovery.
- `.claude/settings.json` lets Claude Code run the tests and the scripted program without asking, and denies reading `.env`. Its `ask` rule makes a `--live` run ask you every time, because it costs money.
