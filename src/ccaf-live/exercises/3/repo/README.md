# Exercise 3: Build a Structured Data Extraction Pipeline

A pipeline that turns short research papers into study records: title, study type, publication month, sample size, funder, DOI and cited works. Each step of the exercise adds a part. All papers are invented.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/) (`anthropic` and `jsonschema` both need it). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` wherever this file says `python`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-exercise3` folder.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `jsonschema` (checks a record against the rules; the scripted runs need it too) and `anthropic` (the Claude API, only for `--live`). For the scripted runs alone, `pip install jsonschema` is enough.
5. Run the first page, with scripted replies (no key, no cost, the same output every time): `python -m extraction.extract`. The other pages: `python -m validation.retry`, `extraction.few_shot`, `batch.pipeline` (100 papers, on a simulated clock), `review.routing`. Each ends with `PASS` or `FAIL` lines, one for each thing the exercise asks you to verify. Scripted replies test the code; they say nothing about how well Claude reads papers, which is what `--live` is for.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m extraction.extract --live`: Claude reads the three papers, 3 calls. `CLAUDE_MODEL` in `.env` picks the model. Every page calls the Claude API with your key, and none needs Claude Code: `validation.retry --live` makes about 4 calls, `extraction.few_shot --live` 8 and `review.routing --live` 40, and `batch.pipeline --live` sends a real batch of 10 papers (`--all` sends all 100), which can take up to 24 hours. If you use the `ant` CLI, `ant auth login` works instead of the `.env` file ([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).

## Project structure

```text
ccaf-exercise3/
├── batch/                        100 papers through the Message Batches API, within the deadline
│   ├── pipeline.py         E3.4  runs the rounds: submit, sort, resubmit only the failures
│   ├── submit.py           E3.4  one request per paper by custom_id; a batch, or one by one
│   ├── failures.py         E3.4  the fix for each failure; splits a long paper, merges its parts
│   ├── deadline.py         E3.4  the 30-hour SLA: how often to submit, which API retries use
│   └── README.md
├── demo/                         scripted replies, a stand-in batch API, PASS/FAIL lines (6 files)
├── extraction/                   one paper in, one study record out
│   ├── extract.py          E3.1  the request; the record only when stop_reason is tool_use
│   ├── verify.py           E3.1  gaps must stay null, and every value must be found in the paper
│   ├── few_shot.py         E3.3  two worked examples in the prompt; scores with and without them
│   ├── scoring.py          E3.3  compares a record with its label, field by field
│   └── README.md
├── papers/                       the invented papers, each with the record a person made from it
│   ├── few_shot/                 the two worked examples that go into the prompt
│   │   ├── office-plants.txt     a narrative paper with inline citations
│   │   ├── quiet-rooms.txt       a table and a reference list
│   │   └── labels.json     E3.3  the right record of each, and why it is right
│   ├── gaps/                     E3.1, E3.2: 1 complete paper, 2 that leave things out, labels.json
│   ├── layouts/                  E3.3: 4 test papers, one per mix of formats, and labels.json
│   ├── library.py                loads the papers of the three folders above
│   ├── corpus.py                 makes 100 more papers from templates, for E3.4 and E3.5
│   └── README.md
├── review/                       which values a person checks
│   ├── routing.py          E3.5  thresholds per document type and field, then accept or a person
│   ├── accuracy.py         E3.5  runs labelled papers; accuracy by document type and field
│   └── README.md
├── schemas/                      the extraction tool: its arguments are the record
│   ├── study_record.py     E3.1  the record_study tool, used by every step; gaps may be null
│   ├── with_confidence.py  E3.5  the same tool plus a 0-1 confidence for four fields
│   └── README.md
├── tests/                        one test file per page: python -m unittest (5 files)
├── validation/                   check a record, retry with the error, stop in time
│   ├── retry.py            E3.2  resend document + answer + error; stops when a value is absent
│   ├── rules.py            E3.2  the rules a record must pass, and the kind of each error
│   └── README.md
├── .env.example                  copy to .env and paste your key (only for --live)
├── .gitignore                    keeps .env, .venv/ and __pycache__/ out of git
├── CLAUDE.md                     Claude Code reads it first: how to run, test and add a field
├── claude_env.py                 the switch between scripted replies and real Claude (--live)
├── explain.py                    prints the # lines above each step, so a run explains itself
├── requirements.txt              anthropic for --live, jsonschema for the checks
└── README.md                     this file
```

## How it works

```
one paper  -> extraction/extract.py -> record -> validation/rules.py
                                                   |            |
                                              rule broken    all fine -> accepted
                                                   |
                       validation/retry.py: send document + answer + error
                                 |                        |
                         fixed -> accepted      still null -> a person

100 papers -> batch/pipeline.py: the request of E3.3, one custom_id for each paper
              -> only the failures go again
              -> a record that breaks a rule of validation/rules.py goes to a person

new values -> review/routing.py: sure enough for this document type and field?
              -> accepted, or a person checks the value
```

The steps build on each other. The batch sends the prompt with the few-shot examples from `extraction/few_shot.py`. Each record that comes back must pass the rules in `validation/rules.py`, or a person gets the paper.

**Remember:** the schema makes the answer's shape right. A check against the paper catches invented values. Only labelled papers show how often the values are right.

## Open it in Claude Code

Start `claude` in this folder. Claude Code reads `CLAUDE.md` at the start of every session: how to run and test this project, where a new field or rule belongs, and to ask you before a `--live` run, which costs money.
