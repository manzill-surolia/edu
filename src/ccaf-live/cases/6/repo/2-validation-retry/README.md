# Case study 2: Validation-Retry Loop with Error Feedback

An extraction system reads three figures out of financial reports: total revenue, total expenses and net income. Some records fit the JSON schema and are still wrong, because the figures don't add up. The old system rejected every such report. This project checks the figures in code, sends the exact error back to Claude, and saves the corrected record. When the report doesn't give a figure, it doesn't retry: a person gets the report.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies6/2-validation-retry` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `jsonschema` (checks a record against a JSON schema; the scripted run and the tests need it) and `anthropic` (the Claude API, only for `--live`).
5. Run it with scripted replies (no key, no cost, the same output every time): `python -m extraction.pipeline`.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m extraction.pipeline --live`. It makes 9 to 14 short calls. When a reply holds no record, the code asks once more. Claude may read `FR-101` and `FR-102` right the first time; then they need no retry. `CLAUDE_MODEL` in `.env` picks the model.
8. Optional, to open the project in Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then run `claude` in this folder.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
2-validation-retry/
├── .claude/
│   └── settings.json            tests and the run don't ask; no Read of .env, no Edit of a report
├── backend/
│   ├── store.py                 the saved figures, and the reports that wait for a person
│   └── README.md
├── demo/
│   ├── scripted_reports.py      the scripted Claude replies: a first try, and after the error
│   └── README.md
├── extraction/
│   ├── pipeline.py              the program: the request, the retry loop, before and after
│   ├── prompts.py               the system prompt, the first request, the text of the error
│   └── README.md
├── reports/                     four invented financial reports as text
│   ├── FR-101.txt               the case study's figures, with the year before in the next column
│   ├── FR-102.txt               figures in thousands, and a subtotal that looks like the total
│   ├── FR-103.txt               revenue only: expenses and net income follow later
│   ├── FR-104.txt               a report that doesn't add up itself
│   ├── labels.json              the figures a person read in each report, or null
│   ├── reader.py                reads the reports as text, and the labels
│   └── README.md
├── schemas/
│   ├── financial_tool.py        the record as a strict tool, and the check against its schema
│   └── README.md
├── tests/
│   ├── test_figures.py          fifteen tests of the check
│   ├── test_retry.py            thirteen tests of the loop
│   └── README.md
├── validation/
│   ├── figures.py               is each figure in the report, and do the three belong together?
│   ├── decide.py                save, retry, or a person
│   └── README.md
├── .env.example                 copy to .env and paste your key (only for --live)
├── .gitignore                   keeps .env out of git
├── CLAUDE.md                    Claude Code reads it first: when to retry, when to escalate
├── claude_env.py                scripted replies or real Claude (--live); reads .env and the model
├── explain.py                   prints the # lines above each step, so a run explains itself
├── READING_PYTHON.md            how to read the Python here
├── requirements.txt             jsonschema, and anthropic for --live
└── README.md                    this file
```

## How it works

```
report --> Claude --> record --> validation/figures.py: is it printed there? does the sum hold?
             ^                      |
             |                      v
             |                   validation/decide.py
             |                      |-- nothing wrong ---------------------------> saved
             +--- the exact error --|-- misread, and a retry is left
                                    |-- the same figures again, no retry left,
                                    |   or Claude doubts the report -------------> a person
                                    |-- a figure is not in the report -----------> a person, at once
```

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| The schema of the extraction | `TOOL` in `schemas/financial_tool.py` | 1 |
| The check that the figures are consistent | `check()` in `validation/figures.py` | 3 |
| The first extraction, as a tool call | `ask()` in `extraction/pipeline.py`, with `first_request()` from `extraction/prompts.py` | 2 |
| The retry: a `tool_result` with `is_error` and the feedback | `extract_with_retry()` in `extraction/pipeline.py` | 4 |
| The error feedback template | `feedback()` in `extraction/prompts.py` | – |
| The limit, then human review | `decide()` in `validation/decide.py`, then `hand_over()` in `backend/store.py` | 5, 6, 7 |
| `CLAUDE.md`: when to retry, when to escalate | `CLAUDE.md`, and as code in `validation/decide.py` | – |

**Remember:** retry what Claude misread, with the exact error. Never retry what the report doesn't say.

## Retry, or a person?

| Report | First record | The check says | What happens |
| --- | --- | --- | --- |
| `FR-101` | Net income 1,500,000, from the year before | Revenue minus expenses is 2,000,000 | One retry, saved |
| `FR-102` | Revenue 7,900,000, a subtotal | Revenue minus expenses is 1,798,000, not 2,315,000 | One retry, saved |
| `FR-103` | Expenses and net income null | The report has no amount for them | A person, no retry |
| `FR-104` | As printed | Revenue minus expenses is 1,500,000, not 1,400,000 | One retry, the same figures, a person |

`FR-102` shows why code doesn't correct a figure itself. The sum fails, but net income is right and revenue is wrong. Net income "corrected" to 1,798,000 would pass the sum and be wrong in the books.

## Where this project differs from the case study

- The case study forces the tool with `tool_choice: {"type": "tool", ...}`. Claude Opus 5 and Haiku 5.5 accept it. Claude Opus 5.6, the default here, answers with a 400 error, and so do Opus 5.5, Sonnet 5.6 and Sonnet 5.5 ([docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools#forcing-tool-use)). So the code sends `auto` with a strict tool, asks for the call in words, and checks that it came.
- The case study's check returns "Missing required financial fields" for every null, and its loop retries that. Its own `CLAUDE.md` says to escalate when the information is absent. Here code looks for an amount in the report first.
- The error message gives the right sum, and so it tempts a model to write that sum. So the message says not to, and `check()` also wants each figure to be printed in the report.
- The case study allows a gap of 1%. For a net income of $2,000,000 that is $20,000, enough to hide a small misread. For a loss, 1% of a negative number is negative, so every loss would fail. Here the gap may be one in the last printed digit.
- With `max_retries=2` the case study's loop stops after two tries, so it retries once. Here `MAX_RETRIES = 2` means two retries.
- The case study repeats the whole report in the error message. Here the report is still the first message of the conversation, so the error repeats only the lines to read again. If your retry starts a new conversation, send all three again: report, failed record, error.
- Every field is in `required`, so a gap is a null that everyone can see, as the [docs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs/troubleshooting#a-value-is-made-up-or-missing) advise.

## What the run proves, and what it doesn't

- It proves what the code does: which errors it finds, what the second request holds, and which reports are saved. The misread figures are put in by hand. Real Claude may read them right the first time, and a retry may also fail.
- The check can't tell which period a figure is from. If Claude takes all three figures from the year before, they are printed and they add up. Only a comparison with labelled reports shows that, so step 7 compares with `reports/labels.json`.
- The check knows a few words for each figure ("net income", "net profit") and US number formats. When it can't read a report, a person gets it.

## Open it in Claude Code

- `CLAUDE.md` loads at the start of every session: how to run and test, and when to retry or escalate.
- `.claude/settings.json` lets Claude Code run the tests and the scripted program without asking. It denies reading `.env` and changing a report. Its `ask` rule makes a `--live` run ask you every time, because it costs money.
