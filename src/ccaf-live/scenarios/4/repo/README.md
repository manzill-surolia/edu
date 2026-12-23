# Scenario 4: Developer Productivity with Claude

An agent that helps engineers explore unfamiliar code, understand a legacy system, write boilerplate and automate repetitive work. It uses Claude's built-in tools (Read, Write, Edit, Bash, Grep, Glob) and MCP servers. The code it works on is Depot, a small shipping program from 2011.

| Folder | What it does | Exam page |
| --- | --- | --- |
| `agent/` | The four jobs (fix a bug, explore, plan tests, write boilerplate), the tools and the loop | S4.1, S4.2, S4.5, S4.6 |
| `mcp_server/` | Depot's own MCP server, its tool description, and which servers a developer gets | S4.3, S4.4 |
| `home-example/` | A developer's personal `~/.claude.json`, next to the team's `.mcp.json` | S4.3 |
| `hooks/` | Refuse a write to an existing file, check every new one | S4.6 |
| `templates/` | The request for a new module, with blanks to fill in | S4.6 |
| `legacy/` | The old code the agent explores. Pages change only a temporary copy of it | |
| `demo/` | Sample tasks and scripted Claude replies, so everything runs without a key | |
| `tests/` | One test file per exam page: `python -m unittest` | |

```
task -> agent/loop.py -> Claude: stop_reason = tool_use
              |
              +-> agent/coding_tools.py -> a copy of legacy/depot/
              |       S4.6 puts hooks/write_guard.py before and after every Write and Edit
              |
              +-> agent/scratchpad.py -> NOTES.md, for the next session (S4.5)

.mcp.json -> mcp_server/server.py -> find_callers and depot://modules, read from legacy/depot/
                                     for Claude Code, and for the Agent SDK agent of S4.3

with --live, S4.3 and S4.6 use agent/sdk_agent.py: the Agent SDK runs the loop and brings the real tools
```

**Remember:** search first, read only what the search points to, and let code check the rules and the result.

## Run it

```bash
python -m agent.fix_bug
```

That uses scripted replies: no key, no cost, the same output every time. The tools really run; only Claude's choices are scripted. The other pages: `agent.explore`, `mcp_server.which_servers`, `mcp_server.tool_descriptions`, `agent.legacy_session`, `agent.boilerplate`.

## Run it with real Claude

1. `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`)
3. Open `.env` and paste your key after `ANTHROPIC_API_KEY=`
4. `python -m agent.explore --live "Where is the tax rate set?"`, with your own question about Depot

`mcp_server.which_servers --live` and `agent.boilerplate --live` run in the Claude Agent SDK. The other files call the Messages API directly. If you already use the `ant` CLI, `ant auth login` works instead of steps 2 and 3 ([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).

## Open it in Claude Code

| File | What Claude Code does with it |
| --- | --- |
| `CLAUDE.md` | Reads it at the start of every session: how to run, test and extend this project |
| `.mcp.json` | Offers the team's two servers, `code-index` and `github` |
| `.claude/settings.json` | Lets `find_callers` run without asking, blocks reading `.env` and changing the sample code |
| `.claude/skills/new-module/SKILL.md` | `/new-module` and a few words: Claude Code puts in the last two lines of `templates/new_module.md`, and Claude fills in their blanks and answers with the new module. `argument-hint` shows you which words |

Start `claude` in this folder and accept `code-index` when it asks. It needs `pip install mcp`; if your Python is called `python3`, set `DEPOT_PYTHON=python3` first. `github` needs a token in `GITHUB_PAT`: leave it out, and Claude Code warns that the variable is missing, as S4.3 shows.
