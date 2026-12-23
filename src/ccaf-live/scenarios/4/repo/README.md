# Scenario 4: Developer Productivity with Claude

An agent that helps engineers explore unfamiliar code, understand a legacy system, write boilerplate and
automate repetitive work, using Claude's built-in tools (Read, Write, Edit, Bash, Grep, Glob) and MCP servers.

| Page | What it shows |
| --- | --- |
| `01_choosing_tools.py` | S4.1 Which tool for which job, and what to do when Edit finds two matches |
| `02_explore_codebase.py` | S4.2 Exploring step by step: entry point, imports, then every name a wrapper gives a function |
| `03_mcp_config/` | S4.3 `.mcp.json`, personal servers, `${VAR}` secrets and a resource |
| `04_tool_descriptions.py` | S4.4 A tool description that gives Claude a reason to choose the tool over Grep |
| `05_legacy_plan_and_sessions.py` | S4.5 A plan that changes, notes on disk, resuming and forking |
| `06_boilerplate_agent.py` | S4.6 A boilerplate agent with a PreToolUse and a PostToolUse hook |

The other files:

- `legacy/`: Depot, a small shipping program from 2011 that every page works on. It has a real bug, so one of its
  tests fails; page 1 fixes it. The pages change only temporary copies, so the bug is there every time.
- `codetools.py`: small versions of Claude Code's built-in tools, and the agent loop.
- `code_index.py`: Depot's own MCP server, with one tool (`find_callers`) and one resource (`depot://modules`).

## Run it

```bash
python 01_choosing_tools.py
python 03_mcp_config/run.py
```

That uses scripted replies: no key, no cost, the same output every time. The tools really run; only
Claude's choices are scripted.

## Run it with real Claude

1. `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`)
3. Open `.env` and paste your key after `ANTHROPIC_API_KEY=`
4. `python 01_choosing_tools.py --live`

If you already use the `ant` CLI, `ant auth login` works instead of steps 2 and 3
([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).

With `--live`, pages 1, 2, 4 and 5 call the Claude API with the tools in `codetools.py`. Pages 3 and 6 run a
real Claude Agent SDK agent.
