# Domain 4: Prompt Engineering & Structured Output

Oakrow Bookkeeping, a made-up office that pays the supplier invoices of small shops. Claude has two main jobs there: it turns invoices into records, and it reviews every change to paydesk, the program that pays them. It also helps with questions about the invoices. A wrong amount or a missed bug costs money, and a review full of small remarks is one that nobody reads. The project is one application with one program per task statement of the domain.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-domain4` folder (Windows 11: right-click the folder and choose **Open in Terminal**).
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `jsonschema` (holds a record against its JSON schema, for Tasks 4.3 to 4.5 and the tests) and `anthropic` (the Claude API, for `--live`). The scripted runs never use the second one.
5. Run the first program with scripted replies (no key, no cost, the same output every time): `python -m criteria.review_desk`. The table under "How it works" has the command of every program.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m criteria.review_desk --live`. It asks for 12 short reviews: 6 pull requests, each with the old prompt and with the rules. The top of every program says how much its `--live` run asks for. `CLAUDE_MODEL` in `.env` picks the model, and a line `CLAUDE_FIRST_MODEL=` the one that reads only the head of a document (`claude-haiku-5-5` if there is none).
8. Optional, to open the project in Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then run `claude` in this folder.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
ccaf-live-domain4/
├── .claude/
│   └── settings.json             Claude Code: tests and scripted runs don't ask; no Read of .env
├── backend/                      Oakrow's pretend systems and data, shared by every program
│   ├── store.py                  comments, the pay list, receipts, findings, and work for a person
│   ├── changes.py                reads the pull requests and numbers their lines
│   ├── decisions.py              what the team decided: a problem or not, and how serious
│   ├── pull_requests/            eight changes to paydesk (8 .diff files), and an author's report
│   ├── invoices.py               the documents that came in, and what a person read in each
│   ├── invoices/                 nine invoices, a receipt and a statement, as text (11 .txt files)
│   ├── questions.py              four questions from the office, and the tool a person would use
│   ├── workloads.py              a made-up month of work, and when each result is needed
│   ├── read_again.py             how often Claude was right, counted by people who did it again
│   └── README.md
├── criteria/                     Task 4.1: what a review may report
│   ├── review_desk.py            the program: the old prompt and the rules on the same changes
│   ├── rules.md                  what to report, what to leave out, three levels, with examples
│   ├── request.py                what is sent for one pull request, and how the reply is read
│   ├── score.py                  findings against the team's decisions, and what was missed
│   ├── old_desk.py               the desk before: "be conservative", and a cut-off on confidence
│   └── README.md
├── examples/                     Task 4.2: a few hard choices, with the reason
│   ├── example_desk.py           the program: the same work with words alone, then with examples
│   ├── invoices.md               three invoices in hard layouts, each with its record
│   ├── reviews.md                three changes: who hears of the error?
│   ├── questions.md              three questions, each with the tool to call first
│   ├── prompt.py                 puts the examples behind an instruction, and checks them
│   ├── request.py                what is sent for an invoice or a question, how a reply is read
│   └── README.md
├── extraction/                   Task 4.3: a strict tool per kind of document
│   ├── record_desk.py            the program: words, a closed schema, an open one, the head first
│   ├── tools.py                  the tools: null for a gap, "other", and extract_metadata
│   ├── request.py                what is sent for a document, and the check that a tool was called
│   ├── old_desk.py               the desk before: JSON on request, and text in every field
│   └── README.md
├── validation/                   Task 4.4: check a record, and send the exact error back
│   ├── check_desk.py             the program: the same question again, then a retry that can help
│   ├── checks.py                 what a schema can't see, and whether a gap can be filled at all
│   ├── retry.py                  the error becomes the call's result; one retry, then a person
│   ├── tools.py                  a place for two values that disagree, and ids for credits
│   ├── passes.py                 an invoice read page by page, joined by ids
│   ├── dismissals.py             a detected_pattern in each review finding, and what was dismissed
│   ├── old_desk.py               the desk before: any error, and the same question again
│   └── README.md
├── batches/                      Task 4.5: half the price for work that can wait a day
│   ├── batch_desk.py             the program: one batch for everything, then only what can wait
│   ├── plan.py                   now or a batch, what it costs, and when a batch has to leave
│   ├── send.py                   the review now, a batch, and ordinary calls for what failed
│   ├── failures.py               why a request gave no record, and what goes out instead
│   ├── pages.py                  a document that is too long, page by page, and joined again
│   ├── sample.py                 a new prompt on three documents first, then the whole batch
│   ├── old_desk.py               the desk before: results by position, and all of it again
│   └── README.md
├── review/                       Task 4.6: one question for each instance, and what a person checks
│   ├── pass_desk.py              the program: one pass, its author, then file by file and across
│   ├── across.md                 the rules of the pass across the files, with examples
│   ├── check.md                  how the check judges a finding, and what its confidence means
│   ├── instances.py              what each instance is sent: a file, all files, or the claims
│   ├── routing.py                a verdict for each finding, and where it goes by its level
│   ├── measure.py                a limit for each kind and field, and the alarm of the samples
│   ├── old_desk.py               the review before: all in one request, or by the author itself
│   └── README.md
├── course/                       the course lectures' samples, one folder per course module
├── demo/                         scripted Claude, so everything runs without a key
│   ├── review_day.py             a scripted Claude that reviews PR-61 to PR-66
│   ├── example_day.py            a scripted Claude that reads invoices, reviews PR-67, picks a tool
│   ├── record_day.py             a scripted Claude that fills in the fields a schema has
│   ├── check_day.py              a scripted Claude that repairs only what an error names
│   ├── batch_day.py              a stand-in for the API, with batches that take no real time
│   ├── pass_day.py               a scripted Claude that reviews PR-68, whole and in passes
│   └── README.md
├── tests/
│   ├── test_criteria.py          the rules of Task 4.1
│   ├── test_examples.py          the rules of Task 4.2
│   ├── test_extraction.py        the rules of Task 4.3
│   ├── test_validation.py        the rules of Task 4.4
│   ├── test_batches.py           the rules of Task 4.5
│   ├── test_review.py            the rules of Task 4.6
│   └── README.md
├── .env.example                  copy to .env and paste your key (only for --live)
├── .gitignore                    keeps .env out of git
├── CLAUDE.md                     Claude Code reads it first: how to run, test and extend
├── claude_env.py                 scripted replies or real Claude (--live); reads .env
├── explain.py                    prints the # lines above each step of a run
├── READING_PYTHON.md             how to read the Python here
├── requirements.txt              jsonschema, and anthropic for --live
└── README.md                     this file
```

## How it works

```
a document comes in --> backend/invoices/
  in a hard layout --> examples/request.py, with examples/invoices.md --> Claude
    a complete record -----> the pay list, each invoice once
    a gap -----------------> a person
  of any kind --> extraction/request.py, with extraction/tools.py --> Claude
    the sums agree --------> the pay list, each invoice once
    a receipt -------------> the books
    another kind, or the sums differ --> a person
  with a check behind it --> validation/checks.py: the record against its document
    an error, and the value is there --> validation/retry.py --> Claude, once more
    two values disagree ---> a person, with both
  many, and nobody waits --> batches/: one request for each, at half the price, within 24 hours
    a right record --------> the pay list
    anything that failed --> its cause decides what changes, and only this goes out again
  read, but is it right? --> review/measure.py: how often right, for each kind and each field
    sure enough -----------> nobody checks it, but a person reads a sample every month
    not sure, or a scan ---> a person

a developer changes paydesk, and waits --> backend/pull_requests/
                                    |
criteria/rules.md                   v
  what to report       --> criteria/request.py --> Claude --> findings as JSON
  what to leave out                                              |-- finished --> comments on the pull request
  how serious it is                                              |-- broke off -> a person reviews it
                                                                 v
              criteria/score.py: the team's decisions say what was a problem, and what was missed

a change with many files --> review/: a new instance for every question
  each file alone, then one pass across all of them --> findings
  a check of each finding: true or not, and how sure?
    true -------------------> its level decides: it closes the merge, or it is a comment
    not sure enough --------> a person looks first
```

| Task | Folder | Program | Command |
| --- | --- | --- | --- |
| 4.1 Explicit criteria | `criteria/` | `review_desk.py`: say what to report and what to leave out | `python -m criteria.review_desk` |
| 4.2 Few-shot prompting | `examples/` | `example_desk.py`: show a few hard choices, and say why | `python -m examples.example_desk` |
| 4.3 Tool use and JSON schemas | `extraction/` | `record_desk.py`: a strict shape, with room for the true answer | `python -m extraction.record_desk` |
| 4.4 Validation and retry | `validation/` | `check_desk.py`: send back the exact error, and only when it can help | `python -m validation.check_desk` |
| 4.5 Batch processing | `batches/` | `batch_desk.py`: half the price for work that can wait a day | `python -m batches.batch_desk` |
| 4.6 Multi-pass review | `review/` | `pass_desk.py`: one question at a time, so that nothing hides | `python -m review.pass_desk` |

**Remember:** say exactly what you want and what you don't, and show how a hard case is decided. Then count, and compare with what people decided.

## Open it in Claude Code

- `CLAUDE.md` loads at the start of every session: how to run and test, and where a change belongs.
- `.claude/settings.json` lets Claude Code run the tests and the scripted programs without asking, and denies reading `.env`. Its `ask` rule makes a `--live` run ask you every time, because it costs money.
