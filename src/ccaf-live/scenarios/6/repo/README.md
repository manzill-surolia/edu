# Scenario 6: Structured Data Extraction

Turns supplier invoices and purchase receipts into records an accounts payable ledger can use: extract with a JSON schema, check the result, retry what a retry can fix, and send the doubtful ones to a person.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` wherever this file says `python`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-example6` folder.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API, for `--live`) and `jsonschema` (checks a record against a JSON schema). Only `extraction.missing_values` and the tests need `jsonschema`; the other scripted runs need neither package.
5. Run the first page, with scripted replies (no key, no cost, the same output every time): `python -m extraction.extract`. The other pages: `python -m extraction.missing_values`, `extraction.few_shot`, `validation.retry`, `batch.nightly`, `review.routing`.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m extraction.extract --live`. Every page's `--live` calls the Claude API with your key; none of them needs Claude Code. `batch.nightly --live` sends a real batch at half the price and waits for it, then up to two more for the failures: each often takes minutes, and at most 24 hours. A record that fails a check is then retried with an ordinary call. If you use the `ant` CLI, `ant auth login` works instead of the `.env` file ([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
ccaf-live-example6/
├── .claude/
│   └── settings.json           Claude Code: the tests run, .env is never read, inbox/ can't change
├── batch/                      the night run, on the Batch API at half the price
│   ├── nightly.py              sends a batch, matches results by custom_id, resends only failures
│   ├── failures.py             why a request in a batch failed, and the change that fixes it
│   ├── split.py                splits a document that is too long, joins its pages' records again
│   └── README.md
├── demo/                       scripted replies and batch results, so runs need no key (7 files)
├── documents/
│   ├── inbox/                  the invented invoices and receipts, as text files (11 files)
│   ├── reader.py               reads a document from inbox/ by its id
│   └── README.md
├── downstream/
│   ├── ledger.py               the ledger, in memory: each vendor and document number posted once
│   └── README.md
├── evals/
│   ├── field_scores.py         scores two prompts against the labels and names the wrong fields
│   ├── labels.json             the right record for 10 of the documents, written by a person
│   ├── labels.py               reads labels.json; demo/ builds its scripted replies from it
│   └── README.md
├── extraction/                 from a document's text to a record
│   ├── extract.py              the request to Claude, and the check that a tool was called
│   ├── missing_values.py       what a closed schema refuses, and the next step for each kind of gap
│   ├── few_shot.py             the prompt with worked examples, compared with the plain one
│   ├── examples.py             the examples: one per format, with the reason behind each answer
│   └── README.md
├── review/
│   ├── routing.py              process(), the one path of every document: to the ledger or a person
│   ├── calibration.py          works out a threshold per document type and field
│   ├── review_log.csv          90 values people checked: the confidence given, right or wrong
│   └── README.md
├── schemas/
│   ├── tools.py                the strict tools: one per document type, or one for every type
│   ├── fields.py               every field once, with room for null, "other" and "unclear"
│   └── README.md
├── tests/                      one test file per page: python -m unittest (6 files)
├── validation/
│   ├── retry.py                sends the document, the failed record and the errors back
│   ├── rules.py                the checks a schema can't do: sums, amounts, dates, missing values
│   └── README.md
├── .env.example                copy to .env and paste your key (only for --live)
├── .gitignore                  keeps .env, .venv/ and your own Claude Code files out of git
├── CLAUDE.md                   Claude Code reads it first: how to run, test and extend the project
├── claude_env.py               the switch between scripted replies and real Claude (--live)
├── explain.py                  prints the # lines above each step, so a run explains itself
├── READING_PYTHON.md           how to read the Python here
├── requirements.txt            anthropic for --live, jsonschema for missing_values and the tests
└── README.md                   this file
```

## How it works

```
                documents/inbox/*.txt
                 |                 |
   one document now               many, overnight, at half the price
   extraction/extract.py          batch/nightly.py
                 |                 |
                 +--------+--------+   both send the same request,
                          |            with the tools from schemas/
                          v
              validation/rules.py      do the sums, amounts and dates hold?
              validation/retry.py      a second look can fix it: send the errors back
                          |
                          v
              review/routing.py        no errors left, and sure enough
                 |                 |   for this type and field?
                 | yes             | no
                 v                 v
   downstream/ledger.py           a person; what they find belongs
                                  in review/review_log.csv
```

Every document takes this one path: `process()` in `review/routing.py`. A night's batch only brings the first record. `python -m review.routing` takes a few documents the whole way, `python -m batch.nightly` a night's worth. The other programs each show one part of the path, on documents from the same inbox.

**Remember:** the schema gets the shape right, code checks the values, and a person takes what neither can settle.

## Open it in Claude Code

| File | What Claude Code does with it |
| --- | --- |
| `CLAUDE.md` | Reads it at the start of every session: how to run, test and extend this project |
| `.claude/settings.json` | Lets the tests run without asking, and blocks reading `.env` and changing a source document |
