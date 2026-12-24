# Domain 3: Claude Code Configuration & Workflows

Quillgate Books, a made-up online bookshop: web pages in React, an API in Python, a database. Six developers work on it with Claude Code. This project is their repository: a small part of the shop, and the files that set Claude Code up for everybody on the team, on their laptops and on GitHub. There is one program per task statement of the domain. Each program works out what Claude Code does with those files, and why.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-domain3` folder (Windows 11: right-click the folder and choose **Open in Terminal**).
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `jsonschema` (checks data against a schema, for Task 3.6 and the tests) and `anthropic` (the Claude API, for `--live`). The runs without `--live` never use the second one. The shop's own packages are for its tests only: see `src/README.md`.
5. Run the first program (no key, no cost, the same output every time): `python -m memory.who_gets_what`. The table under "How it works" has the command of every program.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m commands.run_a_command --live`, `python -m planning.start_a_ticket --live` or `python -m refine.next_message --live`. The last one shows you the code that Claude wrote and asks before it runs it. `python -m ci.pipeline --live` starts the real `claude` eight times, so do step 8 first; your Claude Code login is enough for it. `CLAUDE_MODEL` in `.env` picks the model. The programs of Tasks 3.1 and 3.3 have no `--live` run, because they never call Claude.
8. Optional, for the real Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), run `claude` in this folder and type `/context all` to see the same files load. Type `/` to see the team's commands.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
ccaf-live-domain3/
├── .claude/                  the team's set-up for Claude Code, in git
│   ├── CLAUDE.md             standards for every file; imports two pages of docs/
│   ├── commands/             team commands: one file each, and the file's name is the command
│   │   ├── summarize-pr.md   /summarize-pr: a branch as JSON, with an example
│   │   ├── new-migration.md  /new-migration: only a person can start it
│   │   ├── review-pr.md      /review-pr: the review that runs on GitHub
│   │   └── missing-tests.md  /missing-tests: the tests that a file doesn't have yet
│   ├── rules/                standards for one kind of file, each with its own paths
│   │   ├── react-components.md  the parts of a web page, in every folder
│   │   ├── react-testing.md  tests of web pages, in every folder
│   │   ├── api-handlers.md   the API: handlers, webhooks, clients
│   │   ├── database-queries.md  where a query belongs: for the database and the API
│   │   └── terraform.md      the files in infra/
│   ├── skills/               team skills: one folder each, with a SKILL.md
│   │   ├── codebase-scan/SKILL.md  context: fork, so what it reads stays out of your way
│   │   └── refactor-imports/SKILL.md  disallowed-tools: it can't run or delete anything
│   └── settings.json         programs don't ask, --live does; no Read of .env, no edit of the cases
├── .github/                  what GitHub reads
│   └── workflows/            one file per pipeline
│       ├── claude-review.yml  the review of a pull request, after every push
│       └── claude-tests.yml  one job writes tests, another job reviews them
├── backend/                  the team's pretend systems, shared by every program
│   ├── github.py             one pull request on GitHub: its diff and its comments
│   ├── store.py              developers, standards, tickets, bugs, facts, a log of what loaded
│   └── README.md
├── ci/                       Task 3.6: Claude Code in a pipeline
│   ├── pipeline.py           the program: a pull request in the pipeline, before and after
│   ├── claude_cli.py         the two claude -p commands, what they append, a new machine per job
│   ├── request.py            what a run gets: the diff, the earlier findings, the tests there are
│   ├── result.py             what comes out: is it a result, which comments, is the check green
│   ├── old_jobs.py           the same jobs before, each with one mistake
│   ├── findings-schema.json  the form of a review: file, line, finding, fix, severity
│   ├── tests-schema.json     the form of new tests: code, why, name
│   └── README.md
├── claude_code/              a small model of Claude Code that follows its docs
│   ├── session.py            what loads at the start, and what a file brings in
│   ├── files.py              reads CLAUDE.md files, rules, frontmatter and @path imports
│   ├── globs.py              which files a pattern stands for: *, ** and {a,b}
│   ├── print_mode.py         claude -p as a script sees it: JSON and an exit code
│   ├── skills.py             who has which command, the text Claude gets, may this tool call run
│   ├── tools.py              Read, Grep, Edit, Bash ... on a copy of src/ in memory
│   └── README.md
├── commands/                 Task 3.2: slash commands and skills
│   ├── run_a_command.py      the program: what happens after the slash, before and after
│   ├── old_setup.py          the same commands before, each with one mistake
│   └── README.md
├── course/                   the course lectures' samples, one folder per course module
├── demo/                     sample input
│   ├── first_day.py          who starts Claude Code, and the five files that get opened
│   ├── kofis_day.py          what Kofi types, and a scripted Claude that scans and edits
│   ├── moving_day.py         the patterns Tomas tries, and files of next month
│   ├── monday.py             what Tomas says about four tickets, and a scripted Claude
│   ├── checkout_code.py      the TypeScript that this scripted Claude writes
│   ├── four_requests.py      what Ines and Kofi type for four jobs, and a scripted Claude
│   ├── api_code.py           the Python that this scripted Claude writes
│   ├── payment_pull_request.py  a webhook for payments, after each of two pushes
│   ├── payment_review.py     a scripted Claude that reviews it and writes tests
│   └── README.md
├── docs/                     the team's pages
│   ├── error-contract.md     what every error says; .claude/CLAUDE.md imports it
│   ├── commits.md            what a commit looks like; .claude/CLAUDE.md imports it
│   ├── migrations.md         how the database changes; only src/database/CLAUDE.md imports it
│   ├── onboarding.md         the first day of a new developer: what has to load
│   └── README.md
├── home-example/             two pretend home folders; in real life outside the project
│   ├── nadia/.claude/CLAUDE.md  how Nadia likes to work, and no standard
│   ├── nadia/.claude/commands/my-analysis.md  her own command
│   ├── ines/.claude/CLAUDE.md  how Ines likes to work
│   ├── ines/.claude/skills/scan-and-draw/SKILL.md  her version of a team skill
│   └── README.md
├── infra/                    the machines the shop runs on, in Terraform
│   ├── main.tf               the provider, two variables, the module for the database
│   ├── database/main.tf      the PostgreSQL database, which no plan can delete
│   ├── staging.tfvars        the name and the size for staging
│   ├── production.tfvars     the same two for production
│   └── README.md
├── memory/                   Task 3.1: where a standard has to be written
│   ├── who_gets_what.py      the program: a new developer's Claude, before and after
│   ├── old_setup.py          the set-up before, with its mistakes, and a repair that fails
│   └── README.md
├── planning/                 Task 3.4: plan mode or direct execution
│   ├── start_a_ticket.py     the program: four tickets, and how each one starts
│   ├── look.py               counts in the code: files, shared values, functions without a test
│   ├── plan_mode.py          a conversation in plan mode: no edit before the yes
│   ├── moment-to-date-fns.md  an approved plan in git, in three steps
│   └── README.md
├── refine/                   Task 3.5: what to send when the first version isn't right
│   ├── next_message.py       the program: examples, tests, bugs and questions, before and after
│   ├── cases.py              what has to come out: 40 cases of four jobs
│   ├── check.py              runs the new code on every case and says what differs
│   ├── interview.py          a conversation in which Claude can ask before it builds
│   ├── billing-examples.md   three customer records with the exact result
│   └── README.md
├── rules/                    Task 3.3: standards that load for one kind of file
│   ├── move_to_rules.py      the program: from one long CLAUDE.md to rules, with a check
│   ├── old_setup.py          the long CLAUDE.md, and repairs that change nothing
│   ├── log-loaded-rules.json  settings for Claude Code: write down each rule that loads
│   └── README.md
├── src/                      the bookshop: the files that Claude opens
│   ├── components/           small parts that any page can use
│   │   ├── BuyButton.tsx     puts one copy of a book into the basket
│   │   ├── BuyButton.test.tsx  a click, and a shop that doesn't answer
│   │   ├── NewBadge.tsx      marks a book that came out in the last 30 days
│   │   └── NewBadge.test.tsx  one new book, one older book
│   ├── checkout/             where the customer pays
│   │   ├── payment/          the payment and its checks, which share one state
│   │   │   ├── PaymentForm.tsx  asks for the card and runs the checks in their order
│   │   │   ├── PaymentForm.test.tsx  cards, a gift card, a missing postcode
│   │   │   ├── card.ts       is the card's number right, and is it American Express?
│   │   │   ├── gift-card.ts  takes the gift card off the price
│   │   │   ├── postcode.ts   checks the postcode; American Express must have one
│   │   │   ├── problem.ts    the sentence that the customer reads
│   │   │   └── state.ts      the one object that all these files read or change
│   │   ├── AddressForm.tsx   where the parcel goes
│   │   ├── AddressForm.test.tsx  a right postcode and a wrong one
│   │   ├── DeliveryDay.tsx   on which day it comes; crashes without a day (ticket QB-251)
│   │   ├── DeliveryDay.test.tsx  one day in words
│   │   └── README.md
│   ├── orders/               a customer's orders
│   │   ├── OrderCard.tsx     one order in the list
│   │   ├── OrderCard.test.tsx  its book and its day
│   │   ├── OrderMonth.tsx    the heading of a month, with the number of orders
│   │   ├── OrderMonth.test.tsx  only this month counts
│   │   ├── ReturnNote.tsx    the last day to send a book back
│   │   └── ReturnNote.test.tsx  30 days after the delivery
│   ├── shared/               what the pages share
│   │   ├── basket.ts         asks the API to put a book into the basket
│   │   ├── dates.ts          writes a day as text, and counts days
│   │   ├── dates.test.ts     both functions of dates.ts
│   │   ├── warehouse.ts      does an order still leave today?
│   │   └── warehouse.test.ts  the clock in Berlin, in winter and in summer
│   ├── signin/               the old sign-in, almost without tests
│   │   ├── SignInForm.tsx    email and password
│   │   ├── attempts.ts       counts wrong passwords and says how long to wait
│   │   ├── go-back.ts        the page to go back to, never another website
│   │   ├── password.ts       what is wrong with a new password
│   │   ├── password.test.ts  the only test file in this folder
│   │   ├── refresh.ts        gets a new token before the old one ends
│   │   ├── reset-link.ts     the link for a new password: its code, and its one hour
│   │   ├── session.ts        keeps the token in the browser
│   │   └── token.ts          reads what is inside the token
│   ├── api/                  the API, in Python
│   │   ├── clients/payments.py  the payment provider; asking twice charges once
│   │   ├── handlers/create_order.py  saves an order and charges the customer
│   │   ├── handlers/test_create_order.py  its four tests, for pytest
│   │   ├── middleware/error_reply.py  the fields that every error has
│   │   ├── refunds/check.py  is a refund right? It has three bugs on purpose
│   │   ├── refunds/test_check.py  its tests, which miss the three bugs
│   │   ├── webhooks/stock.py  the warehouse says how many copies it has
│   │   ├── requirements.txt  the packages of the API and its tests
│   │   └── README.md
│   ├── database/             every query of the shop
│   │   ├── migrations/001_orders.up.sql  makes the tables for books and orders
│   │   ├── migrations/001_orders.down.sql  takes them away again
│   │   ├── CLAUDE.md         what holds only in this folder; imports docs/migrations.md
│   │   ├── orders.py         the queries about orders
│   │   ├── repository.py     the base class: a connection and transaction()
│   │   ├── stock.py          the queries about the stock
│   │   └── README.md
│   └── README.md
├── tests/
│   ├── test_memory.py        the rules of Task 3.1
│   ├── test_commands.py      the rules of Task 3.2
│   ├── test_rules.py         the rules of Task 3.3
│   ├── test_planning.py      the rules of Task 3.4
│   ├── test_refine.py        the rules of Task 3.5
│   ├── test_ci.py            the rules of Task 3.6
│   └── README.md
├── .env.example              copy to .env and paste your key (only for --live)
├── .gitignore                keeps .env and your own Claude Code files out of git
├── CLAUDE.md                 Claude Code reads it first: how to run, test and extend
├── REVIEW.md                 for reviews only: what to report, what to leave out, how serious
├── claude_env.py             scripted replies or real Claude (--live); reads .env
├── explain.py                prints the # lines above each step of a run
├── READING_PYTHON.md         how to read the Python here
├── package.json              the web pages: packages, npm test
├── requirements.txt          jsonschema, and anthropic for --live
├── tsconfig.json             the TypeScript settings of the web pages
└── README.md                 this file
```

## How it works

Each developer has a clone of this repository and a home folder. Claude Code puts instructions from both into one context:

```
on one laptop only          in git, so on every laptop
~/.claude/CLAUDE.md   -->   CLAUDE.md, .claude/CLAUDE.md   -->   docs/error-contract.md, docs/commits.md   (at the start)
                            .claude/rules/*.md with paths                              (when a matching file is opened)
                            src/database/CLAUDE.md         -->   docs/migrations.md    (when Claude works in that folder)
```

`claude_code/session.py` follows this for one person and reads the real files. `backend/store.py` knows what the team agreed on. The
first program compares the two: which standards are in the context of each developer, for each file? With the old set-up, Nadia's Claude knew
the React standards and the one of Sam, who is new, did not: they were in Nadia's home folder. Now all six developers get the same.

A standard for one kind of file waits in `.claude/rules/` until Claude opens such a file. Which pattern does a rule need? The program of
Task 3.3 takes one long CLAUDE.md apart, opens every file after each move, and names the files that get too little or too much.

A job is no standard. It is a command or a skill in `.claude/`, and it loads when somebody types its name:

```
/codebase-scan src/api   -->   .claude/skills/codebase-scan/SKILL.md   -->   a subagent reads the files   -->   its answer comes back
```

How does a ticket start? The program of Task 3.4 looks at the code that the ticket touches. One clear place: Claude edits at once. Many
files, several ways or a shared state: Claude works in plan mode, and nothing changes before somebody says yes to the plan.

What do you send when the first version isn't right? The program of Task 3.5 runs each version on the team's cases. A longer description
leaves the same gaps open. A pair of input and output, a failing test or an answer to Claude's question closes them.

And when nobody is there to answer? On GitHub, `claude -p` runs with one text on stdin, prints JSON and ends. Each job is a new machine, so a run
knows the repository and its request, and nothing else. The program of Task 3.6 follows a pull request through it:

```
push   -->   ci/request.py: the diff, the earlier findings   -->   claude -p "/review-pr"   -->   ci/result.py: comments, exit code
```

The files of `.claude/` work there too: the review has the same nine standards for a webhook as Ines on her laptop. The tests that Claude writes are
reviewed in another job, because the session that wrote them still has its reasons.

This project has a CLAUDE.md in both places where a project's file can be, to show that both load. In your own project, one is enough.

| Task | Folder | Program | Command |
| --- | --- | --- | --- |
| 3.1 CLAUDE.md: hierarchy, scope, modules | `memory/` | `who_gets_what.py`: a standard that the team needs goes in git | `python -m memory.who_gets_what` |
| 3.2 Slash commands and skills | `commands/` | `run_a_command.py`: a job is a file with a name, a place to work and limits | `python -m commands.run_a_command` |
| 3.3 Path-specific rules | `rules/` | `move_to_rules.py`: a file brings the standards for its kind, and no others | `python -m rules.move_to_rules` |
| 3.4 Plan mode or direct execution | `planning/` | `start_a_ticket.py`: what a ticket touches decides whether a plan comes first | `python -m planning.start_a_ticket` |
| 3.5 Iterative refinement | `refine/` | `next_message.py`: a result says more than another description | `python -m refine.next_message` |
| 3.6 Claude Code in CI/CD | `ci/` | `pipeline.py`: a run ends, returns data, and knows only what you send | `python -m ci.pipeline` |

**Remember:** ask who needs an instruction, and for which files. The answers name the file it belongs in. What only one run needs goes into its request.

## Open it in Claude Code

- Type `/context all`: under **Memory files** are `CLAUDE.md`, `.claude/CLAUDE.md` and the two pages it imports.
- Ask Claude to read `src/database/orders.py`. A `Loaded` line in the terminal names `src/database/CLAUDE.md`.
- Start with `claude --settings rules/log-loaded-rules.json` and ask Claude to read `infra/main.tf`. `rules/loaded.jsonl` then says which
  rule loaded, and for which file.
- `docs/onboarding.md` goes through all of it, as a new developer does.
- Type `/` for the team's commands: `/summarize-pr`, `/new-migration`, `/codebase-scan` and `/refactor-imports`. `/review-pr` and
  `/missing-tests` are for the pipeline. `commands/README.md` says what each one does. `/codebase-scan src/api` works on the download as it
  is. `/summarize-pr` compares with `main`, so it needs a git repository.
- Start with `claude --permission-mode plan` and ask for ticket QB-252 from `backend/store.py`. Claude reads the files and shows a plan. No
  file has changed when it asks for your yes. `planning/README.md` has the line for each ticket.
- Ask for `slug(title)` in `src/api/books/slug.py` with the results in `@refine/cases.py`, and tell Claude to run `python -m refine.check slug`
  until every case is right. `refine/README.md` has a line like this for each of the four jobs.
- In a git repository with a branch: `git diff main...HEAD | claude -p "Which case has no test? One line each."` answers and ends.
  `ci/README.md` has the steps of the whole review for your terminal. The first lines of `.github/workflows/claude-review.yml` say how to use
  it on GitHub.
- `.claude/settings.json` lets Claude Code run the tests and the programs without asking. It denies reading `.env` and editing the cases in
  `refine/`. Its `ask` rule makes a `--live` run ask you every time, because it costs money.
