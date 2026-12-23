# Exercise 1: Build a Multi-Tool Agent with Escalation Logic

An expense assistant for the employees of a small company. It looks up claims, pays back those up to $500 and
sends the rest to a manager. The five steps build one project: each file imports the ones before it.

| Page | What it shows |
| --- | --- |
| `step1_tools.py` | E1.1 Four MCP tools, two of them easy to confuse |
| `step2_loop.py` | E1.2 The agentic loop: `stop_reason` decides what happens next |
| `step3_errors.py` | E1.3 Structured errors: transient, validation, permission and business |
| `step4_hook.py` | E1.4 A hook that blocks payments over $500 and opens a ticket with the manager |
| `step5_multi_concern.py` | E1.5 A message with four concerns, split up, handled and answered in one reply |

`expenses.py` is the pretend expense system the tools talk to: claims, payments and tickets, held in memory.
`claude_env.py` reads your `.env` file and switches between scripted and real Claude.

## Run it

```bash
python step1_tools.py
```

That uses scripted replies: no key, no cost, the same output every time. Each step ends with `PASS` or `FAIL`
lines for what the exercise asks you to test. In a scripted run they show that the code around Claude works: the
retry was sent, the hook blocked the payment. How well Claude itself does, you only see with `--live`.

## Run it with real Claude

1. `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`)
3. Open `.env` and paste your key after `ANTHROPIC_API_KEY=`
4. `python step1_tools.py --live`

Real Claude may take another route than the script, for example sending a $1,240 claim to the manager without
trying to pay it first. A `FAIL` line there is worth reading: compare the tool calls with what you expected.

If you already use the `ant` CLI, `ant auth login` works instead of steps 2 and 3
([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).
