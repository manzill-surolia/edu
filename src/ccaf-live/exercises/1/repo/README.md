# Exercise 1: Build a Multi-Tool Agent with Escalation Logic

An expense assistant for the employees of a small company. It looks up claims, pays back those up to $500 and sends larger ones to a manager. The five steps of the exercise are the parts of this one project.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` wherever this file says `python`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-exercise1` folder.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API, for `--live`), `mcp` (the MCP server that Claude Code starts) and `claude-agent-sdk` (only for the test of the Agent SDK version of the hook, which is skipped without it). The scripted runs need none of them.
5. Run the first page, with scripted replies (no key, no cost, the same output every time): `python -m mcp_server.tools`. The other pages: `python -m agent.loop`, `mcp_server.errors`, `hooks.payment_limit`, `agent.concerns`. Each run ends with `PASS` or `FAIL` lines for what the exercise asks you to test. In a scripted run they show that the code around Claude works: the retry was sent, the hook blocked the payment. How well Claude itself does, you only see with `--live`.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m agent.concerns --live "What did I claim in November 2026?"` (without a message it runs the sample and its checks). Every page takes `--live` and calls the Messages API with your key; none needs Claude Code. `CLAUDE_MODEL` in `.env` picks the model. Real Claude may take another route than the script, for example sending the $1,240 claim to the manager without trying to pay it first. A `FAIL` line there is worth reading: compare the tool calls with what you expected. If you use the `ant` CLI, `ant auth login` works instead of the `.env` file ([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
ccaf-exercise1/
├── .claude/
│   └── settings.json           Claude Code: look-ups run, payments and tickets ask you, .env denied
├── agent/                      the expense agent itself
│   ├── loop.py                 the agentic loop: stop_reason decides what happens next
│   ├── concerns.py             the complete agent: one message, several concerns, one checked reply
│   ├── prompts.py              the system prompt, with the rules for failed tools from errors.py
│   ├── wiring.py               agent_tools(): the only way to the tools, hook and retry cap first
│   └── README.md
├── backend/
│   ├── expenses.py             the pretend expense system: 5 claims, payments, tickets, OUTAGES
│   └── README.md
├── demo/                       sample messages, scripted Claude replies, PASS/FAIL lines (6 files)
├── escalation/
│   ├── workflow.py             opens a ticket with the manager, or adds to the claim's open one
│   └── README.md
├── hooks/
│   ├── payment_limit.py        the hook: no payment over $500, the claim goes to a manager instead
│   └── README.md
├── mcp_server/
│   ├── tools.py                the four tools: the descriptions Claude chooses by, strict schemas
│   ├── errors.py               each failure: a category, isRetryable, a description; capped retries
│   ├── server.py               runs a call and always returns a result; --serve: a real MCP server
│   └── README.md
├── tests/                      one test file per page: python -m unittest (5 files)
├── .env.example                copy to .env and paste your key (only for --live)
├── .gitignore                  keeps .env, .venv/ and your own Claude Code files out of git
├── .mcp.json                   Claude Code: starts mcp_server/ as a real MCP server
├── CLAUDE.md                   Claude Code reads it first: how to run, test and extend the project
├── claude_env.py               the switch between scripted replies and real Claude (--live)
├── explain.py                  prints the # lines above each step, so a run explains itself
├── READING_PYTHON.md           how to read the Python here
├── requirements.txt            the packages for --live, the MCP server and the Agent SDK test
└── README.md                   this file
```

## How it works

```
employee -> agent/concerns.py: a list of concerns
                  |
                  v
            agent/loop.py -> Claude: stop_reason = tool_use
                  |
                  v
   hooks/payment_limit.py -- over $500 --> escalation/workflow.py -> ticket
                  |
                  v
     mcp_server/server.py -> backend/expenses.py
                  |
                  v
     result, or an error with a category -> back to Claude
                  |
                  v
            Claude: stop_reason = end_turn -> reply checked against the list
```

**Remember:** descriptions guide the choice of tool, error categories guide the next move, and a hook guarantees a rule.

## Open it in Claude Code

| File | What Claude Code does with it |
| --- | --- |
| `CLAUDE.md` | Reads it at the start of every session: how to run, test and extend this project |
| `.mcp.json` | Offers the four tools of `mcp_server/` as a real MCP server (Mac/Linux: change `python` to `python3` if needed) |
| `.claude/settings.json` | Lets the two look-ups run, asks you before a payment or a ticket, and blocks reading `.env` |

Install [Claude Code](https://code.claude.com/docs/en/setup), start `claude` in this folder and accept the `expenses` server when it asks. It needs `pip install mcp`. The $500 limit holds there too, because `mcp_server/server.py --serve` puts the same guard in front of the tools.
