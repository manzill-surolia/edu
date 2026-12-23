# Scenario 1: Customer Support Resolution Agent

A support agent that handles returns, billing disputes and account issues through four tools:
`get_customer`, `lookup_order`, `process_refund` and `escalate_to_human`. The target is 80% or more of
cases solved on first contact, while knowing when to hand over to a person.

| Page | What it shows |
| --- | --- |
| `01_agent_loop.py` | S1.1 The agent loop, driven by `stop_reason` |
| `02_mcp_server.py` | S1.2 MCP tools: descriptions, schemas and structured errors |
| `03_refund_hook.py` | S1.3 A hook: no refund before `get_customer`, none over $500 |
| `04_escalate.py` | S1.4 When to hand a case to a person, and when not to |
| `05_case_facts.py` | S1.5 Trimmed tool output and a block of exact case facts |
| `06_full_agent.py` | S1.6 The full agent, its hand-over note, and a score against 80% |

Helper files:

- `backend.py` is the pretend support system the tools talk to.
- `support_agent.py` is the loop of S1.1 as a function, with a hook before and after each tool call. Pages 2 to 6 use it.
- `claude_env.py` reads your `.env` and switches between scripted replies and real Claude.

## Run it

```bash
python 01_agent_loop.py
```

That uses scripted replies: no key, no cost, the same output every time.

## Run it with real Claude

1. `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`)
3. Open `.env` and paste your key after `ANTHROPIC_API_KEY=`
4. `python 01_agent_loop.py --live`

`03_refund_hook.py --live` runs in the Claude Agent SDK. The other pages call the Messages API directly.

`python 02_mcp_server.py --serve` offers the same four tools as a real MCP server over stdio. To try them in Claude
Code: `claude mcp add support -- python /full/path/to/02_mcp_server.py --serve`

If you already use the `ant` CLI, `ant auth login` works instead of steps 2 and 3
([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).
