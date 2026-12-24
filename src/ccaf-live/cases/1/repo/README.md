# Case studies 1: Customer Support Resolution Agent

Scenario 1's three case studies, each as a project of its own that you can run. Every project starts from the problem the case study describes and fixes it in code.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, and unzip it. You get the folder `ccaf-live-case-studies1` with one folder per case study.
3. Open a terminal in a case study's folder, for example `ccaf-live-case-studies1/1-tool-ordering` (Windows 11: right-click the folder and choose **Open in Terminal**). Each one has its own README with the same steps.
4. Optional, so the packages stay inside the project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
5. `pip install -r requirements.txt` installs what that project needs for real Claude. The scripted runs need no packages.
6. Run the project with scripted replies (no key, no cost): the command is in the table below (leave out its `cd` when your terminal is in that folder already). Then its tests: `python -m unittest`.
7. With real Claude: in the project's folder copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, and add `--live` to the command.

## Project structure

```text
ccaf-live-case-studies1/
├── 1-tool-ordering/           Case study 1: no refund before the customer is verified
│   ├── agent/
│   │   ├── loop.py            the program: python -m agent.loop
│   │   └── options.py         which hook runs for which tools
│   ├── hooks/
│   │   └── verify_first.py        the hook that blocks the call
│   ├── mcp_server/
│   │   └── tools.py           the three tools
│   ├── backend/               pretend shop data
│   ├── demo/                  scripted Claude replies
│   ├── tests/                 python -m unittest
│   ├── .claude/               Claude Code settings
│   ├── CLAUDE.md              the rule, for whoever edits the code
│   └── README.md              set up, structure, how it works
├── 2-tool-descriptions/       Case study 2: two look-up tools Claude can tell apart
│   ├── evals/
│   │   ├── compare.py         the program: python -m evals.compare
│   │   └── audit.py           what a description lacks, and which two are too alike
│   ├── mcp_server/
│   │   ├── order_tools.py        the two tool definitions, before and after
│   │   └── lookups.py         the code behind both tools
│   ├── agent/
│   │   └── prompts.py         the decision tree and three examples
│   ├── backend/               pretend order system
│   ├── demo/                  a stand-in for Claude
│   ├── tests/                 python -m unittest
│   ├── .claude/               Claude Code settings
│   ├── CLAUDE.md              the rule for whoever edits a description
│   └── README.md              set up, structure, how it works
├── 3-case-facts/              Case study 3: exact values that a condensed history can't lose
│   ├── agent/
│   │   ├── conversation.py        the program: python -m agent.conversation
│   │   └── history.py         replaces old messages with a recap
│   ├── facts/
│   │   ├── case_facts.py        copies exact values from each tool result
│   │   └── closing.py         checks the last reply against the facts
│   ├── mcp_server/
│   │   └── tools.py           the five tools
│   ├── backend/               pretend shop data, card charges and tickets
│   ├── demo/                  scripted Claude replies
│   ├── tests/                 python -m unittest
│   ├── .claude/               Claude Code settings
│   ├── CLAUDE.md              the rules for whoever edits the facts
│   └── README.md              set up, structure, how it works
└── README.md                  this file
```

## The case studies

| Case study | The problem | The fix | Run |
| --- | --- | --- | --- |
| 1 · Tool Ordering & Prerequisite Enforcement | 12% of refunds skip customer verification | A `PreToolUse` hook blocks the call | `cd 1-tool-ordering` then `python -m agent.loop` |
| 2 · Tool Description Clarity & Selection Reliability | 45% of "check my order" requests fetch the whole order history | Two descriptions that say when to use each tool, and when to use the other | `cd 2-tool-descriptions` then `python -m evals.compare` |
| 3 · Context Management & Error Propagation | The last reply has lost the exact amount, the new status and who did what | A case-facts block, filled from every tool result and sent with every request | `cd 3-case-facts` then `python -m agent.conversation` |

**Remember:** each folder is a complete project. Open its README first.
