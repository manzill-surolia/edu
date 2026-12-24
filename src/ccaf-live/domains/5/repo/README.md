# Domain 5: Context Management & Reliability

Reedmoor Bank is a made-up small bank. Its assistant answers customers over many messages, looks into complaints and reads long documents. The project is one application with one program per task statement of the domain. Each program shows one way in which such work goes wrong when it gets long, and the code that keeps it reliable.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-domain5` folder (Windows 11: right-click the folder and choose **Open in Terminal**).
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API, only for `--live`). The scripted runs don't need it.
5. Run the first program with scripted replies (no key, no cost, the same output every time): `python -m context.long_case`. The table under "How it works" has the command of every program.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m context.long_case --live`. It runs only the part after the fix, about 40 calls. `CLAUDE_MODEL` in `.env` picks the model.
8. Optional, to open the project in Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then run `claude` in this folder.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
ccaf-live-domain5/
├── .claude/
│   └── settings.json         Claude Code: tests and scripted runs don't ask; no Read of .env
├── agent/                    how every program talks to Claude
│   ├── loop.py               the agent loop: run the tools until Claude ends its turn
│   ├── answers.py            one question, one answer: as text or in fixed fields
│   └── README.md
├── backend/                  the bank's pretend systems, shared by every program
│   ├── bank.py               an account, card payments with 40 fields each, disputes
│   ├── case_files.py         a complaint: five issues with 20 log entries each
│   ├── core2/                the code of the bank's core system, to be explored: 21 small files
│   │   ├── desks/            where an order comes from: phone, branch, app
│   │   ├── orders/           takes, checks and keeps standing orders; the days on which they pay
│   │   ├── letters/          the letter for a new order
│   │   ├── migrations/       nine numbered changes of the saved orders
│   │   └── README.md
│   ├── core2_copy.py         copies core2/ into a temporary folder; changes two files at night
│   ├── customers.py          three customers, two with one name; the cases that wait for a person
│   ├── loan_contract.py      a loan contract: six pages, 30 clauses
│   ├── loan_forms.py         500 loan forms a day; the scanner misreads some handwriting
│   ├── market.py             three sources about other banks; each one fails in its own way
│   ├── papers.py             seven papers about the market that don't all agree
│   ├── planning.py           another team's table, which loads the data of a report
│   ├── rules.py              what the support desk may decide, with gaps
│   └── README.md
├── context/                  Task 5.1: long work that keeps its facts
│   ├── long_case.py          the program: one customer's case over many messages and days
│   ├── case_facts.py         cuts each look-up; copies exact values into a block
│   ├── findings.py           investigators that return short, checked fields
│   ├── page_notes.py         a contract read page by page, with notes
│   ├── tool_budget.py        counts what tool definitions take; picks a job's tools
│   ├── old_case.py           the same jobs before, each in one long request
│   └── README.md
├── course/                   the course lectures' samples, one folder per course module
├── demo/                     scripted Claude, so everything runs without a key
│   ├── board_day.py          the board's four questions; a scripted Claude that reads the papers
│   ├── double_order.py       the case of the double order; scripted explorers and coordinator
│   ├── loan_day.py           a scripted Claude that reads one loan form in each request
│   ├── long_day.py           a customer's messages; a scripted Claude that skims the middle
│   ├── morning_queue.py      three conversations; a scripted Claude for the new and the old desk
│   ├── rate_market.py        a question with four areas; a scripted coordinator and its subagents
│   └── README.md
├── errors/                   Task 5.3: errors that go up with the results
│   ├── market_report.py      the program: a coordinator, three subagents, a report with its gaps
│   ├── error_form.py         one form for every error; what each category means
│   ├── subagents.py          what a subagent repairs itself before it reports
│   ├── coverage.py           what each area rests on, and what is missing
│   ├── old_report.py         the report before: "search failed", then an empty list
│   └── README.md
├── escalation/               Task 5.2: who is writing, and when a person takes over
│   ├── support_desk.py       the program: one conversation; every tool call is checked
│   ├── identify.py           several customers with one name: ask, never choose
│   ├── triggers.py           three reasons for a hand-over, each with a proof
│   ├── handover.py           the note for the person: facts from code, two sentences from Claude
│   ├── old_desk.py           the desk before: judgement, confidence and a mood score
│   └── README.md
├── exploration/              Task 5.4: a code base, explored with notes on disk
│   ├── find_cause.py         the program: a coordinator that sends explorers into the code
│   ├── explorer.py           a subagent for one question; its findings need a line as proof
│   ├── manifest.py           the notes on disk: they outlive a crash and notice changed files
│   ├── old_session.py        the exploration before: one session that reads everything
│   └── README.md
├── provenance/               Task 5.6: where each figure comes from
│   ├── board_report.py       the program: seven papers, and a report with sources and dates
│   ├── read_paper.py         one paper into findings; each quote has to stand in the paper
│   ├── compare.py            figures that agree, disagree, or come from different years
│   ├── synthesis.py          the report in fixed parts, checked against its findings
│   ├── old_synthesis.py      the report before: numbers without a source or a date
│   └── README.md
├── review/                   Task 5.5: which values a person checks
│   ├── review_day.py         the program: one day of loan forms, from reading to the list
│   ├── read_form.py          one form into four values, each with its own confidence
│   ├── calibration.py        how often Claude was right; a threshold per field and kind of form
│   ├── worklist.py           the list for people: it fits the day, the most risky forms first
│   ├── old_rule.py           the rule before: one average and one threshold for everything
│   └── README.md
├── tests/
│   ├── test_context.py       the rules of Task 5.1
│   ├── test_errors.py        the rules of Task 5.3
│   ├── test_escalation.py    the rules of Task 5.2
│   ├── test_exploration.py   the rules of Task 5.4
│   ├── test_provenance.py    the rules of Task 5.6
│   ├── test_review.py        the rules of Task 5.5
│   └── README.md
├── tools/                    the tools Claude can call
│   ├── bank_tools.py         five tools for a customer who is known
│   ├── code_tools.py         look around in a folder of code, save a finding, send an explorer
│   ├── desk_tools.py         six tools for a conversation with somebody who isn't known yet
│   ├── market_tools.py       three tools for research, one for each source
│   └── README.md
├── .env.example              copy to .env and paste your key (only for --live)
├── .gitignore                keeps .env out of git
├── CLAUDE.md                 Claude Code reads it first: how to run, test and extend
├── claude_env.py             scripted replies or real Claude (--live); reads .env
├── explain.py                prints the # lines above each step of a run
├── READING_PYTHON.md         how to read the Python here
├── requirements.txt          the package for --live
└── README.md                 this file
```

## How it works

```
Elena Marsh writes
   |
   v
context/long_case.py: history | <case_facts> | her message  -->  Claude
   ^                                 ^                             |
   |                                 | exact values                | a tool call
   |                                 |                             v
   +--- 8 of 40 fields --- context/case_facts.py <--- tools/bank_tools.py -> backend/bank.py
```

This is the first program. All six tell one story of the bank:

1. Elena Marsh disputes three card payments in a conversation of twelve messages. Then her complaint has five issues, and one of them is the rate of her loan, so the bank reads her contract. All three jobs hold their facts in the same way: short notes that code writes or checks, placed next to the question.
2. Two days later the support desk has three conversations. Two customers are called Elena Marsh, so code first makes sure who is writing. It hands a case to a person for a wish, a gap in the rules or no progress, and never for a mood.
3. One of these cases is about the rate of another bank, so on the next day a team of agents looks up what other banks pay. Some sources give no answer, and the report says which.
4. The complaint has one more question: why did the bank's system CORE2 accept the same order twice? A coordinator sends explorers into its code, one question each, and what they find goes to a file.
5. The bank also gets 500 loan forms a day. Claude reads them into fields, and people can check 50 forms. Labelled forms show which values a person has to see.
6. The rate of the other bank comes back: should Reedmoor Bank pay more on savings? The board wants a report from seven papers. Two of them disagree, one only repeats another one, and one can't be read. Every figure in the report has its source and its date.

| Task | Folder | Program | Command |
| --- | --- | --- | --- |
| 5.1 Context over long interactions | `context/` | `long_case.py`: exact facts next to the question | `python -m context.long_case` |
| 5.2 Escalation and ambiguity | `escalation/` | `support_desk.py`: ask who is writing, hand over for a reason | `python -m escalation.support_desk` |
| 5.3 Errors across agents | `errors/` | `market_report.py`: errors go up with the results, gaps go into the report | `python -m errors.market_report` |
| 5.4 Large codebase exploration | `exploration/` | `find_cause.py`: findings go to a file, reading stays with subagents | `python -m exploration.find_cause` |
| 5.5 Human review and confidence | `review/` | `review_day.py`: what a confidence is worth is measured, per field and kind of form | `python -m review.review_day` |
| 5.6 Provenance and uncertainty | `provenance/` | `board_report.py`: every figure keeps its source and date, and doubt stays visible | `python -m provenance.board_report` |

**Remember:** long work fails quietly. The answer still sounds right, so let code keep the facts and say what is missing.

## Open it in Claude Code

- `CLAUDE.md` loads at the start of every session: how to run and test, and the rules that every program keeps.
- `.claude/settings.json` lets Claude Code run the tests and the scripted programs without asking, and denies reading `.env`. Its `ask` rule makes a `--live` run ask you every time, because it costs money.
