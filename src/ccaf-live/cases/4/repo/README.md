# Case studies 4: Developer Productivity with Claude

Scenario 4's three case studies, each as a project of its own that you can run. Every project starts from the problem the case study describes and fixes it in code.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, and unzip it. You get the folder `ccaf-live-case-studies4` with one folder per case study.
3. Open a terminal in a case study's folder, for example `ccaf-live-case-studies4/1-search-tools` (Windows 11: right-click the folder and choose **Open in Terminal**). Each one has its own README with the same steps.
4. Optional, so the packages stay inside the project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
5. `pip install -r requirements.txt` installs what that project needs for real Claude. The scripted runs need no packages.
6. Run the project with scripted replies (no key, no cost): the command is in the table below (leave out its `cd` when your terminal is in that folder already). Then its tests: `python -m unittest`.
7. With real Claude, in a project whose README has a `--live` command: in the project's folder copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, and add `--live` to the command. Case study 2 never calls Claude.

## Project structure

```text
ccaf-live-case-studies4/
├── 1-search-tools/            Case study 1: three search tools Claude can tell apart
│   ├── agent/
│   │   └── explore.py   C4.1  the program: python -m agent.explore
│   ├── mcp_server/
│   │   ├── tool_descriptions.py  C4.1  the three definitions, before and after
│   │   ├── search_tools.py  C4.1  the code behind the three tools
│   │   ├── code_index.py  C4.1  who defines and who uses a name, from the parsed code
│   │   └── server.py    C4.1  the MCP server that offers the tools
│   ├── evals/
│   │   └── noise.py     C4.1  what each match of a text search really is
│   ├── codebase/              a small team calendar to search in
│   ├── demo/                  a stand-in for Claude
│   ├── tests/                 python -m unittest
│   ├── .claude/
│   │   └── skills/
│   │       └── explore/
│   │           └── SKILL.md  C4.1  /explore UserService, in Claude Code
│   ├── .mcp.json        C4.1  registers the MCP server
│   ├── CLAUDE.md        C4.1  the rule for whoever edits a description
│   └── README.md              set up, structure, how it works
├── 2-path-rules/              Case study 2: test conventions that load by the file's path
│   ├── checks/
│   │   ├── which_rules.py  C4.2  the program: python -m checks.which_rules
│   │   ├── rule_loader.py  C4.2  what Claude Code loads at the start, and with a file
│   │   └── coverage.py  C4.2  one rule per test file, and the right one?
│   ├── before/
│   │   └── CLAUDE.md    C4.2  the old file: the conventions of all three areas
│   ├── src/                   part of a gym's old web app, 8 test files in 8 folders
│   ├── demo/                  the files that Claude works on in the run
│   ├── tests/                 python -m unittest
│   ├── .claude/
│   │   ├── commands/
│   │   │   └── generate-test.md  C4.2  /generate-test src/components/Button.tsx
│   │   └── rules/
│   │       ├── testing-api.md  C4.2  for tests of routes and middleware
│   │       ├── testing-database.md  C4.2  for tests of models and database code
│   │       └── testing-frontend.md  C4.2  for tests of components, pages and hooks
│   ├── CLAUDE.md        C4.2  the new, short CLAUDE.md
│   └── README.md              set up, structure, how it works
├── 3-explorer-loop/           Case study 3: an exploring agent whose loop knows when it is done
│   ├── agent/
│   │   ├── explorer.py  C4.3  the program: python -m agent.explorer
│   │   ├── normalizer.py  C4.3  cuts long results, and says what is missing
│   │   ├── prompts.py   C4.3  reads the system prompt from .claude/rules/
│   │   ├── sdk_agent.py  C4.3  the same agent in the Claude Agent SDK
│   │   └── tools.py     C4.3  Grep, Glob and Read
│   ├── before/
│   │   └── explorer.py  C4.3  the two old loops, with their four bugs
│   ├── evals/
│   │   └── flow_check.py  C4.3  how much of the login flow did a run find?
│   ├── codebase/              the web app of a small theatre, to explore
│   ├── demo/                  a stand-in for Claude
│   ├── tests/                 python -m unittest
│   ├── .claude/
│   │   └── rules/
│   │       └── codebase-exploration.md  C4.3  how to explore: the agent's prompt, and a rule
│   ├── CLAUDE.md        C4.3  the rules for whoever edits the loop
│   └── README.md              set up, structure, how it works
└── README.md                  this file
```

## The case studies

| Case study | The problem | The fix | Run |
| --- | --- | --- | --- |
| 1 · MCP Tool Ambiguity in Codebase Exploration | "Where is this class used?" goes to a text search: comments, texts in quotes and longer names come back | Three descriptions with purpose, input, examples, limits, and when another tool is right | `cd 1-search-tools` then `python -m agent.explore` |
| 2 · Path-Specific Rules for Inconsistent Convention Enforcement | One CLAUDE.md holds the test conventions of three areas, and Claude has to work out which part is for the file | One rule per area in `.claude/rules/`, loaded by the path of the test file | `cd 2-path-rules` then `python -m checks.which_rules` |
| 3 · Agentic Loop Control Flow in Codebase Exploration | The agent searches on until its iteration cap, or returns half of the trace | A loop that reads `stop_reason`, runs every call, and reports what isn't finished | `cd 3-explorer-loop` then `python -m agent.explorer` |

**Remember:** each folder is a complete project. Open its README first.
