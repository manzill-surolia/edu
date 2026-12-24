# Domain 2: Tool Design & MCP Integration

The tools that Claude uses at Larkway Travel Insurance, a made-up small insurer. Its claims team asks about policies, claims and documents all day, customers ask for their money, and an agent answers by calling tools. The project is one application with one program per task statement of the domain. Four programs build that tool set, and the later ones use the earlier ones. The fifth is about the tools that Claude Code brings along: with them Claude works on the insurer's own software.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-domain2` folder (Windows 11: right-click the folder and choose **Open in Terminal**).
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API, for `--live`) and `mcp` (the Model Context Protocol, for the real servers of `servers/`). The scripted runs need neither.
5. Run the first program with scripted replies (no key, no cost, the same output every time): `python -m descriptions.document_desk`. The check of the descriptions alone: `python -m descriptions.check`. Then the payout desk: `python -m errors.payout_desk`, the event desk: `python -m roles.event_desk`, the team's MCP servers: `python -m servers.server_desk`, and the portal desk: `python -m builtin.portal_desk`. The table under "How it works" has the command of every program.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m descriptions.document_desk --live`. It makes about 50 short calls, `python -m errors.payout_desk --live` about 35, `python -m builtin.portal_desk --live` about 30, `python -m roles.event_desk --live` and `python -m servers.server_desk --live` about 20 each. `CLAUDE_MODEL` in `.env` picks the model.
8. Optional, to open the project in Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then run `claude` in this folder. Its MCP servers: `python -m servers.try_server` starts our own without Claude, and `servers/variables.example` says which token GitHub's server wants. If there is no command `python` on your Mac or Linux computer, type `export LARKWAY_PYTHON=python3` before you start `claude`, so that our server can start.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
ccaf-live-domain2/
├── .claude/
│   └── settings.json         Claude Code: tests and scripted runs don't ask; no Read of .env
├── agent/                    the part that talks to Claude, shared by the programs
│   ├── loop.py               the agent loop; keeps every call with its input and its result
│   └── README.md
├── backend/                  the insurer's pretend systems, shared by every program
│   ├── store.py              customers, policies, claims, reports, and what was read in a run
│   ├── documents.py          eight documents as text: policies, claim forms, letters, a report
│   ├── public_web.py         two web pages of other companies
│   ├── issue_tracker.py      the pretend GitHub: the open issues of the insurer's software
│   ├── payouts.py            accounts, payouts, tickets, and a pretend bank
│   ├── outages.py            what goes wrong next: a run plans it here
│   └── README.md
├── builtin/                  Task 2.5: Claude Code's own tools, used on the insurer's software
│   ├── portal_desk.py        the program: a question, an issue and a wish, old and new rules
│   ├── rules.py              the prompt: how to look, how to change, how to find out if it works
│   ├── old_rules.py          "open every file", and "search once, then change it"
│   ├── toolbox.py            small versions of Grep, Glob, Read, Edit, Write and Bash
│   ├── working_copy.py       the portal's code as a copy in memory: its changes, its tests
│   ├── story.py              prints the calls of a run in short
│   ├── claims-portal/        the code to work on: the website where the team pays claims
│   │   ├── portal/           16 modules: payouts, letters, statements, search, the log-in
│   │   ├── forms/            a page with three slips to print
│   │   ├── tests/            10 tests in 4 files; one fails until issue #7 is solved
│   │   └── README.md
│   └── README.md
├── course/                   the course lectures' samples, one folder per course module
├── demo/                     scripted Claude, so everything runs without a key
│   ├── desk_questions.py     six labelled questions; a stand-in that reads the descriptions
│   ├── payout_requests.py    customers' messages, labelled failures; a stand-in that reads errors
│   ├── event_report.py       a claim form, earlier findings; a stand-in for a team of three
│   ├── server_sessions.py    three developers, ten new claims; stand-ins for servers and Claude
│   ├── portal_jobs.py        the portal desk's requests; a stand-in that follows the prompt's rules
│   └── README.md
├── descriptions/             Task 2.1: descriptions that let Claude tell tools apart
│   ├── document_desk.py      the program: the same questions with old and new texts
│   ├── contracts.py          the six tools as Claude reads them: a contract each
│   ├── check.py              runs every example; finds a word in the prompt that pulls
│   ├── prompts.py            the system prompt, and the sentence that spoiled the choice
│   ├── old_tools.py          the same tools before, with one short sentence each
│   ├── lookups.py            the code behind the tools
│   └── README.md
├── errors/                   Task 2.2: errors that say what kind of failure it was
│   ├── payout_desk.py        the program: the same four messages, old error and new errors
│   ├── failures.py           the one form of every error, and the categories
│   ├── payout_tools.py       three tools; each failure is named where it happens
│   ├── recovery.py           repeats a call, or picks the team that takes over
│   ├── old_payout.py         the same tools before: "Operation failed" for everything
│   └── README.md
├── roles/                    Task 2.3: each agent has only the tools of its own job
│   ├── event_desk.py         the program: a team of three writes a report on one event
│   ├── team.py               who is in the team, each with a prompt and a short list of tools
│   ├── team_tools.py         four new tools, among them the narrow verify_fact
│   ├── first_call.py         what each tool_choice allows; no forcing first; any, where it's taken
│   ├── gate.py               which call has to wait, and for what
│   ├── old_team.py           the writer before: ten tools, no check of its report
│   └── README.md
├── servers/                  Task 2.4: the team's MCP servers, shared and personal
│   ├── server_desk.py        the program: who has which server; a catalog; GitHub's server; Grep
│   ├── scopes.py             puts the two files together, fills in ${VAR}, looks for secrets
│   ├── session.py            connects to every server: all their tools on one list
│   ├── claims_server.py      our MCP server: six tools, all policies as a resource; beside Grep
│   ├── old_setup.py          three lists in three home folders; an issue search we had built
│   ├── try_server.py         starts the real servers and asks for their tools, no key
│   ├── variables.example     which variables .mcp.json needs, and where their values come from
│   ├── home-example/         stands for a developer's home folder
│   │   ├── .claude.json      her own list, with the one server that only she uses
│   │   ├── tools/
│   │   │   └── data_model.py that server, an experiment
│   │   └── README.md
│   └── README.md
├── tests/
│   ├── test_agent.py         the rules of the shared loop
│   ├── test_descriptions.py  the rules of Task 2.1
│   ├── test_errors.py        the rules of Task 2.2
│   ├── test_roles.py         the rules of Task 2.3
│   ├── test_servers.py       the rules of Task 2.4
│   ├── test_builtin.py       the rules of Task 2.5
│   └── README.md
├── .env.example              copy to .env and paste your key (only for --live)
├── .gitignore                keeps .env out of git
├── .mcp.json                 the team's MCP servers: our claims server and GitHub's
├── CLAUDE.md                 Claude Code reads it first: how to run, test and extend
├── claude_env.py             scripted replies or real Claude (--live); reads .env
├── explain.py                prints the # lines above each step of a run
├── READING_PYTHON.md         how to read the Python here
├── requirements.txt          the packages for --live and for the real MCP servers
└── README.md                 this file
```

## How it works

```
the claims team: "What is the limit for lost baggage on policy LT-204?"
   |
   v
agent/loop.py  -- question + system prompt + the tools' names, descriptions, schemas -->  Claude
   ^                                                                                       |
   |                                                      extract_coverage_terms(LT-204, baggage)
   |                                                                                       v
   +--- limit 2000, deductible 75, the policy's own sentence ---  descriptions/lookups.py -> backend/
```

Claude sees a tool only through its texts. So the project begins with them (2.1), and every later part uses the same tools.
When a tool fails, its error says what kind of failure it was. So the agent can repeat the call, explain a rule, or give the
request to the right team (2.2). When several agents work together, each gets a short list of these tools, and code holds
the order of the calls (2.3). An MCP server offers the same tools to every developer's Claude Code, and a file in git says how to
start it (2.4). The developers also have the tools that Claude Code brings along. With them Claude repairs the claims portal: it
searches before it opens a file, changes one place, and runs the tests (2.5).

| Task | Folder | Program | Command |
| --- | --- | --- | --- |
| 2.1 Tool descriptions and boundaries | `descriptions/` | `document_desk.py`: six tools that Claude can tell apart | `python -m descriptions.document_desk` |
| 2.2 Structured error responses | `errors/` | `payout_desk.py`: errors that say what to do next | `python -m errors.payout_desk` |
| 2.3 Tools per agent and tool choice | `roles/` | `event_desk.py`: each agent has only the tools of its own job | `python -m roles.event_desk` |
| 2.4 MCP servers | `servers/` | `server_desk.py`: one shared file, no secret in it, one catalog | `python -m servers.server_desk` |
| 2.5 Built-in tools | `builtin/` | `portal_desk.py`: search first, read little, change one place | `python -m builtin.portal_desk` |

**Remember:** Claude can only choose and use a tool as well as the tool explains itself, before the call and after it.

## Open it in Claude Code

- `CLAUDE.md` loads at the start of every session: how to run and test, and where a change belongs.
- `.claude/settings.json` lets Claude Code run the tests and the scripted programs without asking, and denies reading `.env`. Its `ask` rule makes a `--live` run ask you every time, because it costs money.
- `.mcp.json` offers two MCP servers. Claude Code asks once whether you want them. `claims` needs `pip install -r requirements.txt`; without a token of yours `github` fails to connect, and the rest works. `/mcp` shows both.
