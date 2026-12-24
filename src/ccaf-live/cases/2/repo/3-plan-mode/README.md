# Case study 3: Plan Mode vs Direct Execution Decision

A small web shop wants to move its API from Express to Fastify: 47 files, 12 routes, and an open question. Wrap Express, or replace it? This project shows what happens when Claude edits one route file at once, and then the way with a plan: measure the request, look in plan mode, check and review the plan, approve it, and do phase 1 with a check behind it. The shop is real JavaScript with tests, so you can also run the result.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies2/3-plan-mode` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API) and `claude-agent-sdk` (Claude Code's own plan mode, started from Python). The scripted run needs neither.
5. Run it with scripted replies (no key, no cost, the same output every time): `python -m session.migrate`. It works in memory, so `src/` on your disk stays as it is.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m session.migrate --live`. Claude plans, does phase 1, and the result is saved in `out/live/`. `python -m session.claude_code --live` asks for the same plan in Claude Code itself and stops before any edit. `CLAUDE_MODEL` in `.env` picks the model.
8. Optional, to run the shop's own tests: install [Node.js](https://nodejs.org/) 22 or newer, then `npm install` and `npm test` in this folder. "Run the shop's tests" below does the same after phase 1.
9. Optional, to work in Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then follow "Try it in Claude Code" below.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
3-plan-mode/
├── .claude/
│   └── settings.json               tests don't ask; plan files go to plans/
├── checks/                         what code can check. No Claude in here
│   ├── contract.py                 the 12 routes before and after a phase
│   ├── plan_check.py               the plan: files, order, tests
│   └── README.md
├── choose/                         plan mode or direct execution?
│   ├── mode.py                     the decision, with its reasons
│   ├── survey.py                   counts files, finds shared parts
│   └── README.md
├── demo/                           scripted Claude, and what it writes
│   ├── direct/                     3 files: one route edited at once, without a plan
│   ├── phase-1/                    8 files: phase 1 of the approved plan
│   ├── migration_session.py        the developer's words and the scripted replies
│   ├── plan-1.json                 the first plan, with five holes
│   ├── plan-2.json                 the second plan, which is approved
│   ├── requests.json               7 requests, each with the way the team chose
│   └── README.md
├── plans/
│   ├── express-to-fastify.md       the approved plan as a file, for every later session
│   └── README.md
├── session/                        one conversation with Claude, in a permission mode
│   ├── migrate.py                  the program: plan, review, phase 1, check
│   ├── loop.py                     the loop: plan mode blocks a Write
│   ├── claude_code.py              the same request in Claude Code itself
│   ├── tools.py                    Glob, Grep, Read, Write and present_plan, in memory
│   ├── prompts.py                  the system prompt, with the rules from CLAUDE.md
│   ├── plan_file.py                writes an approved plan as Markdown
│   ├── save_copy.py                saves the shop after a run in out/, to run its tests
│   └── README.md
├── src/                            the shop's API on Express: 53 files
│   ├── api/                        8 route files with 12 routes, 16 test files
│   ├── db/                         the connection, and a 503 without it
│   ├── flows/                      5 tests that go through several routes
│   ├── lib/                        errors, log, passwords: nothing of Express in here
│   ├── middleware/                 5 handlers that many routes share, 5 test files
│   ├── models/                     users, orders and products (Mongoose)
│   ├── testing/                    starts the shop for a test, with data in memory
│   ├── app.js                      brings everything together
│   ├── server.js                   starts and stops the shop
│   └── README.md
├── tests/
│   ├── test_choose.py              7 tests: plan or direct
│   ├── test_plan_check.py          9 tests: holes in a plan
│   ├── test_contract.py            11 tests: broken promises after a phase
│   ├── test_session.py             10 tests: the two modes, the review, bad inputs
│   └── README.md
├── .env.example                    copy to .env and paste your key (only for --live)
├── .gitignore                      keeps .env, out/ and node_modules/ out of git
├── CLAUDE.md                       when to plan first, and what stays
├── claude_env.py                   scripted replies or real Claude (--live)
├── explain.py                      prints the # lines above each step
├── READING_PYTHON.md               how to read the Python here
├── package.json                    the shop's packages and its npm test: the 47th file
├── requirements.txt                the two packages for --live
└── README.md                       this file
```

## How it works

```
the request -> survey.py counts files -> mode.py: undecided, or many files?
                                          |-- no  -> edit at once, then test
                                          |-- yes -> plan mode
plan mode:   Claude looks -> present_plan -> plan_check.py and the developer
                  ^                               |-- not approved: back, with the reasons
                  |_______________________________|
                                                  |-- approved: the mode is now acceptEdits
acceptEdits: Claude writes phase 1 -> contract.py: same 12 promises? -> npm test -> phase 2
```

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| The decision: plan mode or direct execution | `choose()` in `choose/mode.py`, with the numbers of `choose/survey.py` | 1, 2 |
| 1. Start plan mode | `what_to_type()` in `choose/mode.py`; the mode itself in `session/loop.py` | – |
| 2. Investigation phase | `session/loop.py`: reading runs, a Write is blocked | 3 |
| 3. The design proposal | `demo/plan-1.json`, checked by `checks/plan_check.py` | 4 |
| 4. The developer reviews the plan and answers | `Review` in `session/migrate.py`, then `demo/plan-2.json` | 5 |
| 5. The implementation guide | `plans/express-to-fastify.md`, and `read_routes()` in `checks/contract.py` | 6 |
| 6. Direct execution, phase by phase | `session/loop.py` in the mode `acceptEdits`, then `check_phase()` in `checks/contract.py` | 7, 8 |

**Remember:** plan when a wrong start is expensive. Edit at once when the change is clear and small. A big change needs both: first the plan, then direct execution that follows it.

## Plan or direct: the signs

| Sign | Example in `demo/requests.json` | Start |
| --- | --- | --- |
| Several good ways, and nobody has chosen | SHOP-143, cancel a paid order: 2 files, two open questions | plan |
| Many files change together | SHOP-146, `result` instead of `data`: 19 files, nothing open | plan |
| Both, and parts that everything shares | SHOP-140, Express to Fastify: 47 files | plan |
| One clear fix, and the stack trace names the line | SHOP-142, a search without words: 1 file | direct |
| A clear change in a part that everything shares | SHOP-144, another sentence in the error handler: 3 files | direct |

The number 5 for "many" is this team's own. The number of files alone would send SHOP-143 and SHOP-145 the wrong way.

## Run the shop's tests

The Python check reads the code and runs none of it. The shop's own 42 tests call it over HTTP, without MongoDB. They don't change in the migration, so they compare the old shop with the new one:

```bash
python -m session.save_copy phase-1
cd out/phase-1
npm install
npm test
```

| Version of the shop | What was run while this page was written |
| --- | --- |
| As it is in `src/`, on Express | 42 of 42 pass |
| `direct`: one route file edited without a plan | 36 of 42 pass. All 6 failures are error answers |
| `phase-1` of the plan, Fastify and Express in one server | 42 of 42 pass |
| Phases 2, 3 and 4, done once by hand to test the plan | 42 of 42 pass after each |

That was with Node.js 22.24, Express 5.3, Fastify 5.12 and `@fastify/express` 4.0.

## Try it in Claude Code

Edits to `src/` are real here, so make the folder a git repository first:

```bash
git init -b main
git add .
git commit -m "start"
claude --permission-mode plan "Migrate our codebase from Express to Fastify"
```

1. Claude reads, may ask you something, and shows a plan. Choose **No, keep planning** and say what should change, or press Ctrl+G to edit the plan yourself.
2. The plan file is in `plans/`, because `.claude/settings.json` sets `plansDirectory`. Without it, Claude Code keeps plans in `~/.claude/plans/`, where your team doesn't see them. Compare it with `plans/express-to-fastify.md`.
3. To carry out the plan of this project instead: `claude --permission-mode acceptEdits "Do phase 1 of @plans/express-to-fastify.md"`. Then `npm install`, `npm test`, commit, and the next phase in a new session.
4. In a running session, Shift+Tab goes through the modes. The status bar shows the one you are in.

| In this project | In Claude Code | In the Claude Agent SDK |
| --- | --- | --- |
| `Session(mode="plan")` | `claude --permission-mode plan` | `permission_mode="plan"` |
| `present_plan`, a plan as data | the tool `ExitPlanMode`, a plan as Markdown | the same tool, sent to your `can_use_tool` |
| `Review` says no, with reasons | **No, keep planning** | `PermissionResultDeny(message=...)` |
| `Review` says yes | **Yes, ...** and the mode to go on in | `PermissionResultAllow(...)`; `updated_permissions` can set the mode |

In Claude Code, plan mode doesn't rule out every change. It keeps Claude's file tools from editing your code, but Claude can also run shell commands to explore, and a command can change files. For files that must never change, use a deny rule or a hook.

## Where this project differs from the case study

- The case study moves the middleware in phase 3 and the error handling in phase 4, after the routes. That is `demo/plan-1.json`. The check finds that the first routes would have no shared error handler, so `demo/plan-2.json` moves the shared parts first.
- It keeps the test files for a phase of their own at the end. Here every phase runs the tests of what it changes.
- It wants no second server during the change. Here there is one server too: Fastify, with the old Express app behind it through `@fastify/express` until phase 4. Something has to answer the routes that have not moved yet.
- Its new route catches errors and answers `500` itself, as the old one did. In this shop one error handler answers for all routes, and that is what a route of its own style breaks.
- It says that a wrapper costs 20-30% speed and that Fastify plugins replace most middleware as they are. This project measures no speed, and the shop's own middleware has to be rewritten: Fastify calls it in another way.
- Its last step starts a new session with one sentence. A new session doesn't know the plan, so here the sentence names the plan file.
- It draws plan mode as a text screen with "Continue? (y/n)". Claude Code shows the plan and lets you choose.

## What the run proves

- The counts, the check of the plan and the check after phase 1 work on the real files of `src/`. The scripted run also shows that a Write in plan mode changes nothing.
- The words, the two plans and the JavaScript in `demo/` are written by hand. They say nothing about how well Claude plans.
- `Review` can't tell whether a plan is wise. It gives three fixed answers, and it approves a plan in which code finds no hole. Whether to wrap or replace is a decision for a person who has read the reasons.
- `checks/contract.py` knows the usual ways to write a route. A way it doesn't know is reported as a finding, not passed.
