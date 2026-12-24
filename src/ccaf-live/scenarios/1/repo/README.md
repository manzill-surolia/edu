# Scenario 1: Customer Support Resolution Agent

A support agent that handles returns, billing disputes and account issues through four MCP tools: `get_customer`, `lookup_order`, `process_refund` and `escalate_to_human`. The target is 80% or more of cases solved on first contact, while knowing when to hand over to a person.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` wherever this file says `python`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-example1` folder.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API), `claude-agent-sdk` (the SDK version of the agent) and `mcp` (the MCP server). The scripted runs need none of them.
5. Run the first page, with scripted replies (no key, no cost, the same output every time): `python -m agent.loop`. The other pages: `python -m mcp_server.server`, `hooks.refund_guard`, `policies.escalation`, `agent.case_facts`, `evals.score`.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m agent.support_agent --live "asha@example.com. My lamp A-1001 arrived broken."`. `hooks.refund_guard --live` and `agent.sdk_agent --live` run in the Claude Agent SDK; the others call the Messages API. `CLAUDE_MODEL` in `.env` picks the model. If you use the `ant` CLI, `ant auth login` works instead of the `.env` file for the Messages API programs ([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).
8. Optional, to open the project in Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then see "Open it in Claude Code" below.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
ccaf-live-example1/
├── .claude/
│   └── settings.json           Claude Code: a refund or hand-over asks you first; no Read of .env
├── agent/                      the support agent itself
│   ├── loop.py                 the agent loop: stop_reason decides what happens next
│   ├── sdk_agent.py            the same agent on the Claude Agent SDK, which runs the loop for you
│   ├── case_facts.py           keeps exact ids and amounts from tool results, drops the rest
│   ├── handoff.py              the note for the person who takes over a case
│   ├── support_agent.py        the complete agent: every part working on one customer's case
│   ├── prompts.py              system prompt: the job, today, refund policy, when to escalate
│   └── README.md
├── backend/
│   ├── store.py                pretend shop data; refund checks: own order, delivered, 30 days
│   └── README.md
├── demo/                       scripted Claude replies and sample messages (6 files and a README)
├── evals/
│   ├── score.py                scores the labelled tickets against the 80% target
│   ├── tickets.json            ten tickets, each labelled with the right outcome
│   └── README.md
├── hooks/
│   ├── refund_guard.py         the hook: no refund before the customer is verified, none over $500
│   └── README.md
├── mcp_server/
│   ├── server.py               the MCP server: the four tools, input checks, results
│   ├── schemas.py              the four tool definitions Claude sees
│   ├── errors.py               results Claude can act on: a category, isRetryable and the next move
│   └── README.md
├── policies/
│   ├── escalation.py           when to hand a case to a person, and when not to
│   ├── refund_policy.md        the refund policy in words, sent to Claude in the prompt
│   └── README.md
├── tests/                      one test file per page: python -m unittest (6 files and a README)
├── .env.example                copy to .env and paste your key (only for --live)
├── .gitignore                  keeps .env out of git
├── .mcp.json                   Claude Code: starts mcp_server/ as a real MCP server
├── CLAUDE.md                   Claude Code reads it first: how to run, test and extend the project
├── claude_env.py               scripted replies or real Claude (--live): reads .env, sets the model
├── explain.py                  prints the # lines above each step, so a run explains itself
├── READING_PYTHON.md           how to read the Python here
├── requirements.txt            the packages for --live and the MCP server
└── README.md                   this file
```

## How it works

```
customer -> agent/loop.py -> Claude: stop_reason = tool_use
                  |
                  v
   hooks/refund_guard.py (before) -> mcp_server/server.py -> backend/store.py
                  |                                               |
   agent/case_facts.py (after)  <------------ result -------------+
                  |
                  v
            Claude: stop_reason = end_turn -> answer, or a ticket for a person
```

**Remember:** hard rules go in code, judgement calls in the prompt, exact values in the case facts.

## Open it in Claude Code

| File | What Claude Code does with it |
| --- | --- |
| `CLAUDE.md` | Reads it at the start of every session: how to run, test and extend this project |
| `.mcp.json` | Offers the four tools of `mcp_server/` as a real MCP server, behind the refund guard (Mac/Linux: change `python` to `python3` if needed) |
| `.claude/settings.json` | Lets the two look-ups run, asks you before a refund or a hand-over, and blocks reading `.env` |

Start `claude` in this folder and accept the `support` server when it asks. It needs `pip install mcp`.
