# Scenario 1: Customer Support Resolution Agent

A support agent that handles returns, billing disputes and account issues through four MCP tools: `get_customer`, `lookup_order`, `process_refund` and `escalate_to_human`. The target is 80% or more of cases solved on first contact, while knowing when to hand over to a person.

| Folder | What it does | Exam page |
| --- | --- | --- |
| `agent/` | The loop, the prompt, the memory of a case, the hand-over note | S1.1, S1.5, S1.6 |
| `mcp_server/` | The four tools: descriptions, schemas, structured errors | S1.2 |
| `hooks/` | Rules checked in code before a tool runs: verify first, no refund over $500 | S1.3 |
| `policies/` | The refund policy in words, and when to escalate | S1.4 |
| `evals/` | Ten labelled tickets and the score against 80% | S1.6 |
| `backend/` | The support systems behind the tools (pretend data), and the refund checks on an order's data | |
| `demo/` | Sample messages and scripted Claude replies, so everything runs without a key | |
| `tests/` | One test file per exam page: `python -m unittest` | |

| File at the top | What it does |
| --- | --- |
| `claude_env.py` | The switch between scripted replies and real Claude (`--live`): reads the key from `.env` and sets the model |
| `explain.py` | Prints the `# ...` lines above each step of a run, so the output explains itself |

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

## Run it

```bash
python -m agent.loop
```

That uses scripted replies: no key, no cost, the same output every time. The other pages: `mcp_server.server`, `hooks.refund_guard`, `policies.escalation`, `agent.case_facts`, `evals.score`.

## Run it with real Claude

1. `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`)
3. Open `.env` and paste your key after `ANTHROPIC_API_KEY=`
4. `python -m agent.support_agent --live "asha@example.com. My lamp A-1001 arrived broken."`

`hooks.refund_guard --live` and `agent.sdk_agent --live` run in the Claude Agent SDK. The other files call the Messages API directly. If you already use the `ant` CLI, `ant auth login` works instead of steps 2 and 3 ([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).

## Open it in Claude Code

| File | What Claude Code does with it |
| --- | --- |
| `CLAUDE.md` | Reads it at the start of every session: how to run, test and extend this project |
| `.mcp.json` | Offers the four tools of `mcp_server/` as a real MCP server, behind the refund guard (Mac/Linux: change `python` to `python3` if needed) |
| `.claude/settings.json` | Lets the two look-ups run, asks you before a refund or a hand-over, and blocks reading `.env` |

Start `claude` in this folder and accept the `support` server when it asks. It needs `pip install mcp`.
