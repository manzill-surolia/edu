# Case study 2: Tool Description Clarity & Selection Reliability

A support agent with two order look-ups: `lookup_order` (one order) and `lookup_customer_order_history` (the whole list). Their descriptions said almost the same thing, so "check my order" often fetched the whole list. This project audits the two descriptions, rewrites them, adds a decision tree and three examples to the prompt, and compares old and new on a small set of labelled requests.

## Set up on your computer

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). Check it in a terminal: `python --version` (Mac/Linux: `python3 --version`; use `python3` and `pip3` wherever this file says `python` and `pip`).
2. Get the code: **Download code** on the page, unzip it, and open a terminal in the `ccaf-live-case-studies1/2-tool-descriptions` folder. Each case study is a project of its own.
3. Optional, so the packages stay inside this project: `python -m venv .venv`, then `.venv\Scripts\activate` (Windows; if PowerShell says that running scripts is disabled, type `cmd` first) or `source .venv/bin/activate` (Mac/Linux).
4. `pip install -r requirements.txt` installs `anthropic` (the Claude API). The scripted run doesn't need it.
5. Run it with scripted replies (no key, no cost, the same output every time): `python -m evals.compare`. The audit alone: `python -m evals.audit`.
6. Run the tests: `python -m unittest` (offline, no key).
7. With real Claude: copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`), paste your key after `ANTHROPIC_API_KEY=`, then `python -m evals.compare --live`. It makes about 30 short calls. `CLAUDE_MODEL` in `.env` picks the model.
8. Optional, to open the project in Claude Code: install it with `curl -fsSL https://claude.ai/install.sh | bash` (Mac/Linux) or `irm https://claude.ai/install.ps1 | iex` (Windows PowerShell) ([setup](https://code.claude.com/docs/en/setup)), then run `claude` in this folder.

## Project structure

New to Python? `READING_PYTHON.md` explains the shortcuts this code uses, such as a for loop in brackets, each with a real line.

```text
2-tool-descriptions/
├── .claude/
│   └── settings.json          Claude Code: tests and scripted runs don't ask; no Read of .env
├── agent/                     the support agent
│   ├── loop.py                the agent loop; keeps which tools were called and what came back
│   ├── prompts.py             the system prompt: the decision tree and three examples
│   └── README.md
├── backend/
│   ├── store.py               pretend order system: 2 customers, 31 orders, a fixed "today"
│   └── README.md
├── demo/
│   ├── scripted_claude.py     a stand-in for Claude that reads the descriptions it is sent
│   └── README.md
├── evals/                     two checks of the descriptions
│   ├── compare.py             the program: each request with old, new, and new words plus prompt
│   ├── audit.py               the audit: what a description lacks, which two are too alike
│   ├── requests.json          five customer requests, each labelled with the tool it needs
│   └── README.md
├── mcp_server/
│   ├── order_tools.py         the two tool definitions, BEFORE and AFTER
│   ├── lookups.py             the code behind both tools
│   └── README.md
├── tests/
│   ├── test_audit.py          four tests of the audit
│   ├── test_order_lookup.py   eight tests of the tools, the loop and the count
│   └── README.md
├── .env.example               copy to .env and paste your key (only for --live)
├── .gitignore                 keeps .env out of git
├── CLAUDE.md                  Claude Code reads it first: the rule for whoever edits a description
├── claude_env.py              scripted replies or real Claude (--live): reads .env, sets the model
├── explain.py                 prints the # lines above each step, so a run explains itself
├── READING_PYTHON.md          how to read the Python here
├── requirements.txt           the one package for --live
└── README.md                  this file
```

## How it works

```
"Please check my order O-13072, it still isn't here."

vague:  "Retrieves order details" / "Retrieves order information"
        -> lookup_customer_order_history -> 25 orders, and no tracking number among them
clear:  "Use it when ..." / "Do not use it for ..., that is ..."
        -> lookup_order -> 1 order, with its tracking number

evals/audit.py        reads the descriptions          no Claude needed
evals/compare.py      sends the labelled requests     agent/loop.py -> mcp_server/lookups.py -> backend/store.py
```

| The case study's step | Where it is in this project | Steps in the run |
| --- | --- | --- |
| 1. Audit the current descriptions | `evals/audit.py`, run on `BEFORE` in `mcp_server/order_tools.py` | 1 |
| 2. Rewrite both with clear differences | `AFTER` in `mcp_server/order_tools.py` | 2 |
| 3. A decision tree | `TREE` in `agent/prompts.py` | 3 |
| 4. A small set of examples | `EXAMPLES` in `agent/prompts.py` | 4 |
| The results, before and after | Steps 5 and 6 in `evals/compare.py` | 5, 6 |

**Remember:** Claude picks a tool by its description. If two descriptions say the same thing, fix them before you add anything else.

## Three set-ups, one change at a time

| Set-up | Tool descriptions | System prompt | What it shows |
| --- | --- | --- | --- |
| `vague` | `BEFORE` | who the customer is | The problem |
| `clear` | `AFTER` | the same | What the descriptions fix: which of the two tools |
| `+ prompt` | `AFTER` | plus the tree and the examples | What the prompt adds: when to call no tool and ask |

The names, the inputs and the code of the tools are the same in all three.

## Where this project differs from the case study

- The case study writes the tool definitions in `.mcp/tools/order_tools.json`, with `output_schema` and `cost_notes`. The Claude API has no such fields in a tool definition, so the result and the cost are in the `description`, and the definitions are Python in `mcp_server/order_tools.py`.
- The case study puts the decision tree in `CLAUDE.md`. Claude Code reads that file; a program that calls the Claude API doesn't. So here the tree is in the system prompt, and `CLAUDE.md` holds the rule for whoever edits the tools.

## What the numbers mean

- The case study reports 45% wrong picks before and 8% after. This project can't confirm that: without `--live` the picks are scripted, by the few rules in `demo/scripted_claude.py`.
- What the scripted run does show is what a wrong pick costs: how many orders and characters come back. That is counted from the tools' real results.
- With `--live` real Claude also reads the tool names and the input fields, so it may pick right even with the vague descriptions. Five requests are too few for a percentage. For your own agent, use many real requests and run each one several times.
- Clear descriptions are longer, and they go with every request. That cost is small and fixed. A wrong pick brings back the whole list, which stays in the conversation.

## Open it in Claude Code

- `CLAUDE.md` loads at the start of every session: how to run and test, and what a description must say.
- `.claude/settings.json` lets Claude Code run the tests and the scripted runs without asking, and denies reading `.env`. Its `ask` rule makes a `--live` run ask you every time, because it costs money.
