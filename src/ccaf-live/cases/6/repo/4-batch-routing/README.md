# Case study 4: Batch Processing with Failure Recovery

An insurer extracts 50,000 claims a day with the Messages API and pays $500 a day. The Message Batches API costs half, but it may take 24 hours. This project sends each claim on the path that fits it: claims that a reviewer waits for go now, and claims for tomorrow's report go in a batch. Then it deals with the requests that failed in the batch: it finds out why, changes what has to change, and sends only those again.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies6/4-batch-routing` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API, only for `--live`). The scripted run and the tests need no packages.
5. Run it with scripted replies (no key, no cost, the same output every time): `python -m routing.day`.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m routing.day --live`. It makes 3 calls and then sends a real batch of 6 requests, and a smaller one if a request fails. A batch often ends within an hour and can take up to 24. The program asks once a minute, so leave the terminal open. `CLAUDE_MODEL` in `.env` picks the model.
8. Optional, to open the project in Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then run `claude` in this folder.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
4-batch-routing/
├── .claude/
│   └── settings.json          tests and the run don't ask; no Read of .env, no Edit of a claim
├── backend/
│   ├── store.py               saved records, claims with a person, requests that were paid for
│   └── README.md
├── claims/
│   ├── inbox/                 nine invented documents: eight texts and one scan
│   ├── inbox.json             the claims in the order they came in, each with its group
│   ├── labels.json            the record a person made of each claim
│   ├── reader.py              reads the inbox and the labels
│   └── README.md
├── demo/
│   ├── pretend_api.py         a stand-in for both APIs, with a clock of its own
│   └── README.md
├── extraction/
│   ├── request.py             the strict tool and the request: the same body for both APIs
│   └── README.md
├── recovery/
│   ├── next_step.py           why a request gave no record, and what is sent instead
│   ├── parts.py               cuts a long document, joins the records of its parts
│   └── README.md
├── routing/
│   ├── day.py                 the program: one morning's claims, before and after
│   ├── router.py              who waits? and does a second batch still fit?
│   ├── costs.py               what each plan costs a day
│   └── README.md
├── sending/
│   ├── send.py                one by one now, or together in a batch; results by custom_id
│   └── README.md
├── tests/
│   ├── test_paths.py          nine tests of the paths, the costs and the deadline
│   ├── test_recovery.py       nineteen tests of the recovery
│   └── README.md
├── .env.example               copy to .env and paste your key (only for --live)
├── .gitignore                 keeps .env out of git
├── CLAUDE.md                  Claude Code reads it first: when to use a batch, what a failure needs
├── claude_env.py              scripted replies or real Claude (--live); reads .env and the model
├── explain.py                 prints the # lines above each step, so a run explains itself
├── READING_PYTHON.md          how to read the Python here
├── requirements.txt           the package for --live
└── README.md                  this file
```

## How it works

```
claim --> does a person wait for it?
            |-- yes --> Messages API, now ----+
            |-- no ---> Message Batches API --+
                                              |
                                              v
  +------------------------> results, matched by custom_id
  |                            |
  |                            |-- a record --------------> saved
  |                            |
  |                            |   no record: why?
  |                            |-- too long --------------> one request for each part --+
  |                            |-- expired, server error -> the same request -----------+
  |                            |-- only text, cut off ----> a changed request ----------+
  |                            |-- anything else ---------> a person                    |
  |                                                                                     |
  +---- a batch, if 24 hours are left before the report. Else now <---------------------+
```

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| Urgent or overnight: which API? | `path_for()` in `routing/router.py` | 1, 2, 3 |
| The batch: one request for each claim, with a `custom_id`, polled until it has ended | `for_claim()` in `extraction/request.py`, `send_batch()` in `sending/send.py` | 4 |
| Separate succeeded and failed results | `read_result()` in `recovery/next_step.py` | 5 |
| Find the type of the error, then retry | `next_requests()` in `recovery/next_step.py` | 6 |
| Cut a document that is too long | `split()` in `recovery/parts.py` | 7 |
| Send the failures again | `process()` in `routing/day.py`, with `path_again()` from `routing/router.py` | 8 |
| Put all results together by `custom_id` | `process()` and `finish()` in `routing/day.py`, `join()` in `recovery/parts.py` | 9 |
| `CLAUDE.md`: when to use a batch, which failure needs what | `CLAUDE.md` | – |

**Remember:** who waits decides the path. The cause of a failure decides the next request.

## What it costs

The case study gives 50,000 claims and $500 a day: one cent for each claim, half a cent in a batch. It doesn't say how many claims are same-day. `SAME_DAY` in `routing/costs.py` is our assumption.

| Same-day claims | All now | All in batches | Backlog in batches | Saved a day |
| --- | --- | --- | --- | --- |
| 5,000 | $500 | $250 | $275 | $225 |
| 15,000 (used here) | $500 | $250 | $325 | $175 |
| 40,000 | $500 | $250 | $450 | $50 |

Recovery changes this a little. Errored and expired requests are free ([docs](https://platform.claude.com/docs/en/build-with-claude/batch-processing#retrieving-batch-results)). An answer that holds only text is paid for, and so is each part of a long document.

## When does the batch have to go out?

Here the batch goes out at 07:00, and the report is read at 09:00 the next day. That is 26 hours: 24 for the slowest batch, and 2 for the claims that failed.

| The first batch ends | Time left | The failures go |
| --- | --- | --- |
| 07:50, as in the scripted run | 25.2 hours | in a second batch |
| 09:00 | 24 hours | in a second batch, just in time |
| 16:00 | 17 hours | through the Messages API |

And if the claims are ready only in the evening, 13 hours before the report is read? They still go in a batch, because nobody is blocked when a claim comes one report later. [Most batches end within an hour](https://platform.claude.com/docs/en/build-with-claude/batch-processing#batch-limitations). But don't promise it. When the hour is fixed, send the batch at least 24 hours before it.

## Where this project differs from the case study

- The case study passes `model` to `batches.create()`. There is no such argument: the model goes into the `params` of each request.
- The case study's `custom_id` is `claim_<id>_<hash>`, and it gets the id back with `split("_")[1]`. An id with a `_` in it loses its end, and all parts of a document end up under one id. Here the `custom_id` is the claim's id, and the claim is looked up in a table.
- In the case study a `succeeded` result without a tool call is counted nowhere, so the claim is lost. Here the code goes through what it sent, not through what came back.
- The case study sends the failures again but doesn't read their results or join the parts. Here the same loop does both, at most three times.
- The case study sends everything again that isn't an invalid request. Here a refusal, a canceled request or a cause we don't know goes to a person.
- The case study looks for the words "prompt is too long". The words of an error message can change, so this project looks at the error's type and at the length of the document. To measure before you send, use [token counting](https://platform.claude.com/docs/en/build-with-claude/token-counting).
- The case study's table names `rate_limit_exceeded`. The API calls it `rate_limit_error`.
- The case study stops asking after one hour. Here the program waits for the end, because every batch ends within 24 hours. If you stop the program, the batch goes on. Its results stay for 29 days under the id that the program printed.
- The case study forces the tool with `tool_choice: {"type": "tool", ...}`. Claude Opus 5 and Haiku 5.5 accept it. Claude Opus 5.6, the default here, answers with a 400 error, and so do Opus 5.5, Sonnet 5.6 and Sonnet 5.5 ([docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools#forcing-tool-use)). So the code sends `auto` with a strict tool, asks for the call in words, and checks that it came.

## What the run proves, and what it doesn't

- It proves what the code does: which claim takes which path, what the second batch holds, and that no claim gets lost.
- The 50 minutes, the expired request and the answer in text are put in by hand. A real batch may need no recovery at all.
- The run counts paid requests, not claims. The long file takes three, and the scan that was refused is free: 10 requests when everything goes now. After the change it is 11, because the answer in text is paid for too.
- With `--live`, `CLM-4103` is short enough for one request, so nothing is cut. `CLM-4104` is refused there too, because Claude doesn't read TIFF.
- The three same-day claims go one after the other. 15,000 claims at 2 to 5 seconds each would take more than 8 hours that way. A real system sends many at the same time, within its [rate limits](https://platform.claude.com/docs/en/api/rate-limits).

## Open it in Claude Code

- `CLAUDE.md` loads at the start of every session: how to run and test, when to use a batch, and what each failure needs.
- `.claude/settings.json` lets Claude Code run the tests and the scripted program without asking. It denies reading `.env` and changing a claim or a label. Its `ask` rule makes a `--live` run ask you every time, because it costs money.
