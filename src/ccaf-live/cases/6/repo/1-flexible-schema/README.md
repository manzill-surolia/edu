# Case study 1: Document Type Misclassification & Schema Flexibility

An insurer takes claims from three sources: online forms saved as PDFs, scanned forms and photographed claim cards. Each source prints the date its own way, so a rigid schema rejected valid claims. This project shows that schema on eight claims, then a flexible one: fields that may be null, the date as printed beside the date in ISO format, `unclear` with a reason, date rules in the prompt, and a check in code that keeps no date with two readings.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies6/1-flexible-schema` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `jsonschema` (checks a record against a JSON schema; the scripted run and the tests need it) and `anthropic` (the Claude API, only for `--live`).
5. Run it with scripted replies (no key, no cost, the same output every time): `python -m extraction.extract`.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m extraction.extract --live`. It makes 16 short calls, two per claim. When a reply holds no record, the code asks once more. `CLAUDE_MODEL` in `.env` picks the model.
8. Optional, to open the project in Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then run `claude` in this folder.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
1-flexible-schema/
├── .claude/
│   ├── rules/
│   │   └── extraction.md        the team's standards; loads when Claude opens an extraction file
│   └── settings.json            tests and the run don't ask; no Read of .env, no Edit of a form
├── demo/
│   ├── scripted_claims.py       the scripted Claude replies: eight per schema
│   └── README.md
├── documents/                   eight invented claims from three sources
│   ├── digital/                 online forms saved as PDFs: claimDate, ISO (2 claims)
│   ├── scanned/                 scanned forms: claim_date, with slashes (4 claims)
│   ├── legacy/                  photographed claim cards: date_claimed (2 claims)
│   ├── labels.json              the claim date a person read in each form, or null
│   ├── reader.py                reads the claims as text, and the labels
│   └── README.md
├── extraction/
│   ├── extract.py               the program: the call to Claude, the eight claims before and after
│   └── README.md
├── prompts/
│   ├── flexible.md              the prompt after: eight date rules, each with a reason
│   ├── rigid.md                 the prompt before, to compare with
│   ├── load.py                  reads a prompt without its comments, and the rows of its table
│   └── README.md
├── schemas/
│   ├── claim_tool.py            the rigid and the flexible schema, and the check against a schema
│   └── README.md
├── tests/
│   ├── test_dates.py            six tests of the date check and the prompt's table
│   ├── test_claims.py           ten tests of the schemas, the routes and the call
│   └── README.md
├── validation/
│   ├── dates.py                 reads the printed date again; keeps it only with one reading
│   ├── routing.py               process, process with a note, or human review
│   └── README.md
├── .env.example                 copy to .env and paste your key (only for --live)
├── .gitignore                   keeps .env out of git
├── CLAUDE.md                    Claude Code reads it first: no claim rejected, no date guessed
├── claude_env.py                scripted replies or real Claude (--live); reads .env and the model
├── explain.py                   prints the # lines above each step, so a run explains itself
├── READING_PYTHON.md            how to read the Python here
├── requirements.txt             jsonschema, and anthropic for --live
└── README.md                    this file
```

## How it works

```
rigid:     form -> claimDate, required, ISO only -> "01/15/2024" is refused: REJECTED
                                                 -> "03/04/2024" becomes 2024-03-04: accepted, a guess

flexible:  form -> claimDateRaw         "03/04/2024"   what the form prints
                   claimDateNormalized  null           ISO, or null
                   dateConfidence       unclear        certain, probable or unclear
                   dateNote             "March 4 or April 3 ..."
                      |
                      v
           validation/dates.py     one reading, and Claude gave the same? if not: null
                      |
                      v
           validation/routing.py   process | process with a note | human review
```

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| The schema before the change | `RIGID_TOOL` in `schemas/claim_tool.py` | 1 |
| The updated schema | `FLEXIBLE_TOOL` in `schemas/claim_tool.py` | 2 |
| The updated prompt with normalization rules | `prompts/flexible.md` | 3 |
| Development step 1: the extraction handler | `extract()` in `extraction/extract.py` | 4 |
| Development step 2: the check after the extraction | `validation/dates.py`, then `validation/routing.py` | 5, 6, 7 |
| The rule file for the team | `.claude/rules/extraction.md` | – |

**Remember:** give a missing value a true answer (null), keep the text as printed, and let code check the date. Then no valid claim is rejected for its format, and a date that can mean two days waits for a person.

## Null, unclear, or a converted date

| The form | `claimDateRaw` | `claimDateNormalized` | `dateConfidence` | Route |
| --- | --- | --- | --- | --- |
| prints `01/15/2024` | `01/15/2024` | `2024-01-15` | `certain` | process |
| prints `Jan 15, 2024` | `Jan 15, 2024` | `2024-01-15` | `probable` | process with a note |
| prints `03/04/2024`, no order | `03/04/2024` | null | `unclear` | human review |
| has no claim date | null | null | null | human review |

"Not ISO" is no reason for `unclear`: a date that can be read is converted. `unclear` is for a date that is there and that nobody can settle.

## Where this project differs from the case study

- The case study forces the tool with `tool_choice: {"type": "tool", "name": "extract_claim"}`. Claude Opus 5 and Haiku 5.5 accept it. Claude Opus 5.6, the default here, answers with a 400 error, and so do Opus 5.5, Sonnet 5.6 and Sonnet 5.5 ([docs](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools#forcing-tool-use)). So the code sends `auto` with a strict tool, asks for the call in words, and checks that it came.
- The case study lists only `claimId` under `required`. Here every key is listed and the type allows null, as the [docs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs/troubleshooting#a-value-is-made-up-or-missing) advise: Claude can skip an optional key, even when the form has the value.
- The case study says "If ambiguous, explain in dateConfidence", but that field takes one of three words. The reason has its own field here, `dateNote`.
- The case study's validator lets a claim through when `dateConfidence` is `certain`. Here code first reads the printed text itself, because `certain` is Claude's own opinion. The route is called `process`, not `auto-approve`: this program approves no payment.
- `claimAmount` is the amount as printed, with its currency in `currencyCode`. Nothing is converted to dollars.

## What the numbers mean

- The case study reports 77% of claims through before the change and 95% after. This project can't confirm that: the eight claims were picked because they are hard, and without `--live` the replies are scripted.
- What the scripted run does show is what the code does with the same eight claims: which records each schema refuses, which guesses get through, and which claims wait for a person.
- The check in code can't tell which date on the form is the claim date. If Claude copied the incident date, it would get through. Labelled forms show such mistakes, so step 7 compares with `documents/labels.json`.
- Real Claude may convert `01/15/2024` even with the rigid schema. Then the claim isn't rejected. A form without a claim date still leaves it no true answer that fits.

## Open it in Claude Code

- `CLAUDE.md` loads at the start of every session: how to run and test, and the two promises nobody may weaken.
- `.claude/rules/extraction.md` loads when Claude reads or edits a file in `schemas/`, `prompts/`, `extraction/` or `validation/`. Try it: ask Claude to add the two-digit year `01/15/24`, which the code can't read yet. Then check that the prompt's table and `validation/dates.py` changed together.
- `.claude/settings.json` lets Claude Code run the tests and the scripted program without asking. It denies reading `.env` and changing a form. Its `ask` rule makes a `--live` run ask you every time, because it costs money.
