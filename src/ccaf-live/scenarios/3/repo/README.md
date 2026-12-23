# Scenario 3: Multi-Agent Research System

A coordinator sends research tasks to four subagents (web search, document analysis, synthesis, report writing) and produces a report in which every claim has a source. The question it works on: how do cities cut heat in summer?

| Folder | What it does | Exam page |
| --- | --- | --- |
| `coordinator/` | Plans, delegates, recovers from failures, runs the whole pipeline | S3.1, S3.2, S3.6, parts of S3.3 and S3.5 |
| `subagents/` | The four subagents, and the loop that gives each its own conversation | S3.1, S3.3, S3.6 |
| `tools/` | Three tools, who may use which, and a timeout that doesn't look like "nothing found" | S3.3, S3.5 |
| `provenance/` | Findings as records with a source, and conflicts that stay visible | S3.4 |
| `state/` | The manifest: which task is done, so a restart goes on where it stopped | S3.6 |
| `sources/` | The web pages and city documents behind the tools (all invented, don't quote them) | |
| `demo/` | Sample questions and scripted Claude replies, so everything runs without a key | |
| `tests/` | At least one test per exam page: `python -m unittest` | |

```
question
   |
   v
coordinator/ -- one complete prompt each --> web-search, document-analysis
   ^                                                |
   |                                                v
   +--- provenance/ checks, state/ saves <--- findings: excerpt, url, date
   |
   +--- ALL findings in the prompt ---> synthesis ---> a gap? a new task
   |
   +--- the conclusions ---> report-writer ---> report with numbered sources
```

**Remember:** subagents share nothing. What the coordinator doesn't write into the prompt, they don't know.

## Run it

```bash
python -m coordinator.loop
```

That uses scripted replies: no key, no cost, the same output every time. The other pages: `coordinator.decompose`, `tools.scoped`, `provenance.claims`, `tools.errors`, `coordinator.pipeline`.

## Run it with real Claude

1. `pip install -r requirements.txt`
2. Copy `.env.example` to `.env` (Windows: `copy .env.example .env`, Mac/Linux: `cp .env.example .env`)
3. Open `.env` and paste your key after `ANTHROPIC_API_KEY=`
4. `python -m coordinator.pipeline --live`

Each live run starts several subagents, so it uses more tokens than a single question. The pipeline keeps its files in `research-run/`: stop it, run it again, and it goes on. Delete that folder to start over.

To research something else, change `coordinator/brief.py` (question, areas, measures) and `sources/library.py` (pages and documents). The descriptions of the `read_document` tool and the document-analysis subagent say what the documents hold, so change those too.

`coordinator.sdk_team --live` runs the same team in the Claude Agent SDK. The other files call the Messages API directly. If you already use the `ant` CLI, `ant auth login` works instead of steps 2 and 3 ([quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).

## Open it in Claude Code

| File | What Claude Code does with it |
| --- | --- |
| `CLAUDE.md` | Reads it at the start of every session: how to run, extend and delegate |
| `.claude/agents/` | Offers the four subagents, with the same prompts and tool lists as `subagents/` |
| `.mcp.json` | Offers the three tools as an MCP server (Mac/Linux: change `python` to `python3` if needed) |
| `.claude/settings.json` | Lets the three tools run without asking, and blocks reading `.env` |

Start `claude` in this folder and accept the `research` server when it asks. It needs `pip install mcp`. Then type: "Use the research subagents to find out how cities cut heat in summer." Claude Code is now the coordinator.
