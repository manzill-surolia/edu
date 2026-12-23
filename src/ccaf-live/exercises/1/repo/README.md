# Exercise 1: Build a Multi-Tool Agent with Escalation Logic

An expense assistant for the employees of a small company. It looks up claims, pays back those up to $500 and sends larger ones to a manager. The five steps of the exercise are the parts of this one project.

| Folder | What it does | Exam page |
| --- | --- | --- |
| `mcp_server/` | The four tools with their descriptions, and errors Claude can act on | E1.1, E1.3 |
| `agent/` | The loop, the system prompt, and one reply to a message with several concerns | E1.2, E1.5 |
| `hooks/` | The rule that holds every time: no payment over $500 | E1.4 |
| `escalation/` | Where a blocked claim goes: a ticket for the manager | E1.4 |
| `backend/` | The expense system behind the tools (pretend data) | |
| `demo/` | Sample messages and scripted Claude replies, so everything runs without a key | |
| `tests/` | One test file per exam page: `python -m unittest` | |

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

## Run it

```bash
python -m mcp_server.tools
```

That uses scripted replies: no key, no cost, the same output every time. The other pages: `agent.loop`, `mcp_server.errors`, `hooks.payment_limit`, `agent.concerns`.

Each one ends with `PASS` or `FAIL` lines for what the exercise asks you to test. In a scripted run they show that the code around Claude works: the retry was sent, the hook blocked the payment. How well Claude itself does, you only see with `--live`.

## Run it with real Claude

1. `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`)
3. Open `.env` and paste your key after `ANTHROPIC_API_KEY=`
4. `python -m agent.concerns --live "What did I claim in November 2026?"` (without a message it runs the sample)

Real Claude may take another route than the script, for example sending a $1,240 claim to the manager without trying to pay it first. A `FAIL` line there is worth reading: compare the tool calls with what you expected.

If you already use the `ant` CLI, `ant auth login` works instead of steps 2 and 3 ([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).

## Open it in Claude Code

| File | What Claude Code does with it |
| --- | --- |
| `CLAUDE.md` | Reads it at the start of every session: how to run, test and extend this project |
| `.mcp.json` | Offers the four tools of `mcp_server/` as a real MCP server (Mac/Linux: change `python` to `python3` if needed) |
| `.claude/settings.json` | Lets the two look-ups run, asks you before a payment or a ticket, and blocks reading `.env` |

Start `claude` in this folder and accept the `expenses` server when it asks. It needs `pip install mcp`. The $500 limit holds there too, because `mcp_server/server.py --serve` puts the same guard in front of the tools.
