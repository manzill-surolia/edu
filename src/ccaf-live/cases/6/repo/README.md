# Case studies 6: Structured Data Extraction

Scenario 6's four case studies, each as a project of its own that you can run. Every project starts from the problem the case study describes and fixes it in code.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, and unzip it. You get the folder `ccaf-live-case-studies6` with one folder per case study.
3. Open a terminal in a case study's folder, for example `ccaf-live-case-studies6/1-flexible-schema` (Windows 11: right-click the folder and choose **Open in Terminal**). Each one has its own README with the same steps.
4. Optional, so the packages stay inside the project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
5. `pip install -r requirements.txt` installs what that project needs. Do it before the first run: a scripted run can need `jsonschema`, which checks a record against a JSON schema.
6. Run the project with scripted replies (no key, no cost): the command is in the table below (leave out its `cd` when your terminal is in that folder already). Then its tests: `python -m unittest`.
7. With real Claude: in the project's folder copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, and add `--live` to the command.

## Project structure

```text
ccaf-live-case-studies6/
├── 1-flexible-schema/         Case study 1: no valid claim rejected, no date guessed
│   ├── extraction/
│   │   └── extract.py   C6.1  the program: python -m extraction.extract
│   ├── schemas/
│   │   └── claim_tool.py  C6.1  the rigid and the flexible schema
│   ├── prompts/
│   │   └── flexible.md  C6.1  the date rules, each with a reason
│   ├── validation/
│   │   ├── dates.py     C6.1  keeps a date only when it has one reading
│   │   └── routing.py   C6.1  process, process with a note, or human review
│   ├── documents/             eight invented claims from three sources
│   ├── demo/                  scripted Claude replies
│   ├── tests/                 python -m unittest
│   ├── .claude/
│   │   ├── rules/
│   │   │   └── extraction.md  C6.1  the team's standards for extraction files
│   │   └── settings.json      Claude Code settings
│   ├── CLAUDE.md        C6.1  the two promises, for whoever edits the code
│   └── README.md              set up, structure, how it works
├── 2-validation-retry/        Case study 2: retry a misread figure, never a missing one
│   ├── extraction/
│   │   ├── pipeline.py  C6.2  the program: python -m extraction.pipeline
│   │   └── prompts.py   C6.2  the system prompt and the text of the error
│   ├── validation/
│   │   ├── figures.py   C6.2  is each figure in the report, and does the sum hold?
│   │   └── decide.py    C6.2  save, retry, or a person
│   ├── schemas/
│   │   └── financial_tool.py  C6.2  the financial record as a strict tool
│   ├── reports/               four invented financial reports
│   ├── backend/               saved figures, and reports that wait for a person
│   ├── demo/                  scripted Claude replies
│   ├── tests/                 python -m unittest
│   ├── .claude/               Claude Code settings
│   ├── CLAUDE.md        C6.2  when to retry, when to escalate
│   └── README.md              set up, structure, how it works
├── 3-calibration/             Case study 3: accuracy and a threshold for each claim type
│   ├── calibration/
│   │   ├── report.py    C6.3  the program: python -m calibration.report
│   │   ├── sample.py    C6.3  a fixed number of claims from every type
│   │   ├── accuracy.py  C6.3  right or wrong per field, and how sure Claude said it was
│   │   └── thresholds.py  C6.3  how sure must Claude be? From labelled claims
│   ├── extraction/
│   │   ├── prompt.py    C6.3  the instructions and four examples
│   │   └── extract.py   C6.3  one claim in, one record out
│   ├── review/
│   │   └── routing.py   C6.3  automatic, routine review or detailed review
│   ├── claims/                the month's claims, and 125 that people checked
│   ├── demo/                  a stand-in for Claude
│   ├── tests/                 python -m unittest
│   ├── .claude/
│   │   ├── rules/
│   │   │   └── vehicle-claims.md  C6.3  the team's rule for vehicle claims
│   │   └── settings.json          Claude Code settings
│   ├── CLAUDE.md        C6.3  the rules of measuring, for whoever edits the code
│   └── README.md              set up, structure, how it works
├── 4-batch-routing/           Case study 4: an answer now, or a batch at half the price
│   ├── routing/
│   │   ├── day.py       C6.4  the program: python -m routing.day
│   │   ├── router.py    C6.4  who waits? and does a second batch still fit?
│   │   └── costs.py     C6.4  what each plan costs a day
│   ├── sending/
│   │   └── send.py      C6.4  one by one now, or together in a batch
│   ├── recovery/
│   │   ├── next_step.py  C6.4  why a request gave no record, and what is sent instead
│   │   └── parts.py     C6.4  cuts a long document, joins the records of its parts
│   ├── extraction/
│   │   └── request.py   C6.4  the strict tool and the request, the same for both APIs
│   ├── claims/                one morning's inbox: nine invented claims
│   ├── backend/               saved records, claims with a person, paid requests
│   ├── demo/                  a stand-in for both APIs
│   ├── tests/                 python -m unittest
│   ├── .claude/               Claude Code settings
│   ├── CLAUDE.md        C6.4  when to use a batch, and what a failure needs
│   └── README.md              set up, structure, how it works
└── README.md                  this file
```

## The case studies

| Case study | The problem | The fix | Run |
| --- | --- | --- | --- |
| 1 · Document Type Misclassification & Schema Flexibility | A rigid schema rejects 23% of valid claims | Fields that may be null, the date as printed beside the ISO date, `unclear`, and a check in code | `cd 1-flexible-schema` then `python -m extraction.extract` |
| 2 · Validation-Retry Loop with Error Feedback | A record fits the schema, but its figures don't add up, and the report is rejected | A check in code, the exact error sent back to Claude, at most two retries, and a person for a figure the report doesn't give | `cd 2-validation-retry` then `python -m extraction.pipeline` |
| 3 · Confidence Calibration & Stratified Sampling | 96% right on average hides vehicle claims that are only 78% right | A sample of every claim type, examples in the prompt for the weak type, and a threshold per type from labelled claims | `cd 3-calibration` then `python -m calibration.report` |
| 4 · Batch Processing with Failure Recovery | 50,000 claims a day at full price, but only some of them are needed the same day | The Messages API for claims a reviewer waits for, a batch for the rest, and a new request only for what failed | `cd 4-batch-routing` then `python -m routing.day` |

**Remember:** each folder is a complete project. Open its README first.
