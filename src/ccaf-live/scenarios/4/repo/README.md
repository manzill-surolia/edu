# Scenario 4: Developer Productivity with Claude

An agent that helps engineers explore unfamiliar code, understand a legacy system, write boilerplate and automate repetitive work. It uses Claude's built-in tools (Read, Write, Edit, Bash, Grep, Glob) and MCP servers. The code it works on is Depot, a small shipping program from 2011.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/); each package in `requirements.txt` needs it. Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` wherever this file says `python`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-example4` folder.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API), `claude-agent-sdk` (the Agent SDK in `agent/sdk_agent.py`; it brings its own copy of Claude Code) and `mcp` (Depot's MCP server, `mcp_server/server.py`). The scripted runs need none of them.
5. Run the first page, with scripted replies (no key, no cost, the same output every time): `python -m agent.fix_bug`. The tools really run, on a temporary copy of `legacy/depot/`; only Claude's choices are scripted. The other pages: `python -m agent.explore`, `mcp_server.which_servers`, `mcp_server.tool_descriptions`, `agent.legacy_session`, `agent.boilerplate`.
6. Run the tests: `python -m unittest` (offline, no key). Depot's own `legacy/depot/tests.py` is not among them: one of its tests fails on purpose.
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m agent.explore --live "Where is the tax rate set?"`, or ask your own question about Depot. Every page takes `--live` and uses your key. `mcp_server.which_servers --live` and `agent.boilerplate --live` run a real Agent SDK agent, with the Claude Code that came with the SDK, so there is nothing more to install; the other pages call the Messages API. If you use the `ant` CLI, `ant auth login` works instead of the `.env` file for those Messages API pages ([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).
8. Optional, to open the project in Claude Code (the last section below): install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell); [setup](https://code.claude.com/docs/en/setup) has the other ways.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
ccaf-live-example4/
├── .claude/
│   ├── settings.json               find_callers may run; file tools can't read .env or edit legacy/
│   └── skills/
│       └── new-module/
│           └── SKILL.md            /new-module: drafts one more Depot module from the template
├── agent/                          the four jobs, the coding tools and the loop they share
│   ├── fix_bug.py                  fixes a small bug: find it, change it, prove it with Bash
│   ├── coding_tools.py             small Grep, Glob, Read, Edit, Write, Bash, and why each refuses
│   ├── explore.py                  finds every caller of a function, also under its other names
│   ├── legacy_session.py           plans tests for the old code over two sessions and two forks
│   ├── scratchpad.py               the plan, the findings and the files read, kept in NOTES.md
│   ├── boilerplate.py              writes a new module, with a hook before and after every write
│   ├── loop.py                     the shared loop: runs Claude's tool calls until end_turn
│   ├── sdk_agent.py                the same on the Claude Agent SDK, for two --live runs
│   ├── workspace.py                a throwaway copy of legacy/depot/, so Depot itself never changes
│   ├── console.py                  printing for a narrow terminal
│   └── README.md
├── demo/                           sample tasks, developers and scripted Claude replies (6 files)
├── home-example/                   what Asha has in her home folder
│   ├── .claude.json                Asha's ~/.claude.json: memory everywhere, her code-index here
│   └── README.md
├── hooks/                          rules in code around every write of the boilerplate agent
│   ├── write_guard.py              only new .py files in shop/ may be written, each checked after
│   ├── house_rules.py              the team's rules: docstring, type hints, no shop.compat
│   └── README.md
├── legacy/                         the old code every page works on; agents change only a copy
│   ├── depot/                      Depot, a parcel shipping desk from 2011
│   │   ├── shop/                   its modules
│   │   │   ├── pricing.py          shipping_fee and return_fee: fee += 9 twice, one of them wrong
│   │   │   ├── compat.py           two more names for shipping_fee: calc and get_rate
│   │   │   ├── invoice.py          an invoice's total: shipping plus tax, through get_rate
│   │   │   ├── labels.py           the price line on a parcel label, through compat.calc
│   │   │   ├── nightly.py          the nightly report: changes the tax rate, never puts it back
│   │   │   └── tax.py              sales tax: its calc is another function than compat's calc
│   │   ├── run.py                  the command line: invoice, label, nightly
│   │   ├── tests.py                Depot's own 4 tests: one fails because of the bug
│   │   └── README.md               Depot's own note from 2011
│   └── README.md
├── mcp_server/                     Depot's own MCP server, code-index, and who gets which server
│   ├── which_servers.py            which servers two developers get from .mcp.json, ~/.claude.json
│   ├── server.py                   the MCP server: tool find_callers, resource depot://modules
│   ├── tool_descriptions.py        which tool Claude picks with the vague and the clear description
│   ├── descriptions.py             two descriptions of find_callers, and the server's instructions
│   ├── code_index.py               finds callers and lists modules, from the syntax tree
│   └── README.md
├── templates/                      the team's request for a new module, ready to reuse
│   ├── new_module.md               the request for one more module and its command, with $blanks
│   └── README.md
├── tests/                          one test file per page: python -m unittest (6 files)
├── .env.example                    copy to .env and paste your key (only for --live)
├── .gitignore                      keeps .env, .venv/ and your own Claude Code files out of git
├── .mcp.json                       the team's servers: code-index, and github (needs GITHUB_PAT)
├── CLAUDE.md                       Claude Code reads it first: how to run, test and extend this
├── claude_env.py                   the switch between scripted replies and real Claude (--live)
├── explain.py                      prints the # lines above each step, so a run explains itself
├── READING_PYTHON.md               how to read the Python here
├── requirements.txt                the packages for --live and the MCP server
└── README.md                       this file
```

## How it works

```
task -> agent/loop.py -> Claude: stop_reason = tool_use
              |
              +-> agent/coding_tools.py -> a copy of legacy/depot/
              |       agent/boilerplate.py puts hooks/write_guard.py around every Write and Edit
              |
              +-> agent/scratchpad.py -> NOTES.md, for the next session

.mcp.json -> mcp_server/server.py -> find_callers and depot://modules, read from legacy/depot/
                                     for Claude Code, and for the Agent SDK agent

with --live, which_servers and boilerplate use agent/sdk_agent.py: the Agent SDK runs the loop and brings the real tools
```

**Remember:** search first, read only what the search points to, and let code check the rules and the result.

## Open it in Claude Code

| File | What Claude Code does with it |
| --- | --- |
| `CLAUDE.md` | Reads it at the start of every session: how to run, test and extend this project |
| `.mcp.json` | Offers the team's two servers, `code-index` and `github` |
| `.claude/settings.json` | Lets `find_callers` run without asking, and keeps Claude's file tools from reading `.env` or changing anything in `legacy/` |
| `.claude/skills/new-module/SKILL.md` | `/new-module` and a few words: Claude Code puts in the last two lines of `templates/new_module.md`, and Claude fills in their blanks and answers with the new module. `argument-hint` shows you which words |

Start `claude` in this folder and accept `code-index` when it asks. It runs on the `mcp` package from step 4, so start `claude` in the terminal where your virtual environment is active, if you made one. If your Python is called `python3`, set `DEPOT_PYTHON=python3` first (Mac/Linux: `export DEPOT_PYTHON=python3`). `github` needs a token in `GITHUB_PAT`: leave it out, and Claude Code warns that the variable is missing, as `mcp_server/which_servers.py` shows.
