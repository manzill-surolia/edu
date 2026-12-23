# Case studies 1: Customer Support Resolution Agent

Scenario 1's three case studies, each as a project of its own that you can run. Every project starts from the problem the case study describes and fixes it in code.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` wherever this file says `python`).
2. Get the code: **Download code** on the page, and unzip it. You get the folder `ccaf-live-case-studies1` with one folder per case study.
3. Open a terminal in a case study's folder, for example `cd ccaf-live-case-studies1/1-tool-ordering`. Each one has its own README with the same steps.
4. Optional, so the packages stay inside the project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows) or `source .venv/bin/activate` (Mac/Linux).
5. `pip install -r requirements.txt` installs what that project needs for real Claude. The scripted runs need no packages.
6. Run the project with scripted replies (no key, no cost): the command is in the table below. Then its tests: `python -m unittest`.
7. With real Claude: in the project's folder copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, and add `--live` to the command.

## Project structure

```text
ccaf-live-case-studies1/
├── 1-tool-ordering/           Case study 1: a refund can't run before the customer is verified
│   ├── agent/
│   │   ├── loop.py      C1.1  the program: python -m agent.loop
│   │   └── options.py   C1.1  which hook runs for which tools
│   ├── hooks/
│   │   └── verify_first.py  C1.1  the hook that blocks the call
│   ├── mcp_server/
│   │   └── tools.py     C1.1  the three tools
│   ├── backend/               pretend shop data
│   ├── demo/                  scripted Claude replies
│   ├── tests/                 python -m unittest
│   ├── .claude/               Claude Code settings
│   ├── CLAUDE.md        C1.1  the rule, for whoever edits the code
│   └── README.md              set up, structure, how it works
└── README.md                  this file
```

## The case studies

| Case study | The problem | The fix | Run |
| --- | --- | --- | --- |
| 1 · Tool Ordering & Prerequisite Enforcement | 12% of refunds skip customer verification | A `PreToolUse` hook blocks the call | `cd 1-tool-ordering` then `python -m agent.loop` |

**Remember:** each folder is a complete project. Open its README first.
