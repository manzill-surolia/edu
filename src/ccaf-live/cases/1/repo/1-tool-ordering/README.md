# Case study 1: Tool Ordering & Prerequisite Enforcement

A support agent with three tools: `get_customer`, `lookup_order` and `process_refund`. In production it sometimes paid a refund without verifying the customer first, to whoever shared the name in the email. This project fixes that with a hook: the refund tool cannot run until `get_customer` has matched the customer by email.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies1/1-tool-ordering` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API) and `claude-agent-sdk` (the same agent in the Claude Agent SDK). The scripted run needs neither.
5. Run it with scripted replies (no key, no cost, the same output every time): `python -m agent.loop`.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m agent.loop --live`. `python -m agent.options --live` runs the same request in the Claude Agent SDK, which runs the loop for you. `CLAUDE_MODEL` in `.env` picks the model.
8. Optional, to open the project in Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then run `claude` in this folder.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
1-tool-ordering/
├── .claude/
│   └── settings.json          Claude Code: tests and the scripted run don't ask; no Read of .env
├── agent/                     the support agent
│   ├── loop.py                the program: the loop that runs each tool call through the hooks
│   ├── options.py             which hook runs for which tools; the same table for the Agent SDK
│   ├── prompts.py             the system prompt: asks for the right order, cannot enforce it
│   └── README.md
├── backend/
│   ├── store.py               pretend shop: 3 customers (two share a name), 3 orders, refunds paid
│   └── README.md
├── demo/
│   ├── refund_request.py      one customer message and the scripted Claude replies
│   └── README.md
├── hooks/
│   ├── verify_first.py        the hook: no look-up or refund until get_customer verified the email
│   └── README.md
├── mcp_server/
│   ├── tools.py               the three tool definitions, each naming what must come first
│   └── README.md
├── tests/
│   ├── test_verify_first.py   seven tests of the rule: python -m unittest
│   └── README.md
├── .env.example               copy to .env and paste your key (only for --live)
├── .gitignore                 keeps .env out of git
├── CLAUDE.md                  Claude Code reads it first: the "verify first" rule for whoever edits
├── claude_env.py              scripted replies or real Claude (--live): reads .env, sets the model
├── explain.py                 prints the # lines above each step, so a run explains itself
├── READING_PYTHON.md          how to read the Python here
├── requirements.txt           the two packages for --live
└── README.md                  this file
```

## How it works

```
broken:  customer -> get_customer (by name) -> process_refund             -> WRONG CUSTOMER
fixed:   customer -> get_customer (by email) -> lookup_order -> process_refund

Claude asks for process_refund
   |
   v
hooks/verify_first.py  before_tool: is a customer verified?
   |-- no  --> the tool does not run; Claude gets a tool_result with is_error and the reason
   |-- yes --> mcp_server/tools.py runs it for that customer's own order -> backend/store.py
```

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| 1. The hook: check before, record after | `hooks/verify_first.py` | 3, 4, 6 |
| 2. Register the hook in the agent's options | `agent/options.py` | 1 |
| 3. The rule in the project's memory | `CLAUDE.md` | – |
| 4. Tool descriptions that name the prerequisite | `mcp_server/tools.py` | – |
| 5. The loop returns a blocked call as an error result | `agent/loop.py` | 2, 5, 7 |

**Remember:** a prompt makes the right order likely. A hook makes the wrong order impossible.

## Where this project differs from the case study

- The case study registers its hook in `.claude/agent_config.json` and gives the tools the fields `prerequisite` and `blocked_until`. Neither Claude Code nor the Claude API reads those. A hook goes into `ClaudeAgentOptions.hooks`, as in `agent/options.py` (in Claude Code: under `hooks` in `.claude/settings.json`), and a tool's `description` says what has to come first.
- The case study's hook stops a call by raising an error. In the Agent SDK a hook that raises lets the call go on, unless `on_failure="block"` is set. So this hook returns a deny, and `on_failure="block"` is there in case it crashes.
- The case study's hook asks only whether somebody is verified. This one also checks that the order and the refund belong to that customer.
- The case study also accepts a phone number as proof and sends refunds over $500 to a person. Both are left out, so this project shows one rule.
- An email in the message counts as proof here, as in the case study. Anybody can type an address, so a real shop takes it from the sign-in or sends a code to it.

## Open it in Claude Code

- `CLAUDE.md` loads at the start of every session: how to run and test, and the rule nobody may loosen.
- `.claude/settings.json` lets Claude Code run the tests and the scripted program without asking, and denies reading `.env`. Its `ask` rule makes a `--live` run ask you every time, because it costs money.
